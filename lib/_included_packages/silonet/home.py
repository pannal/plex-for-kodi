"""
Silo's home rows as PM4K's Home reads them: each section of GET /api/v2/home/layout becomes a Plex <Hub> element whose
children are the <Video>/<Directory> elements plexnet builds tiles from (plexlibrary.Hub). The first rows come with
the layout (include_items), the rest from /api/v2/home/sections/{id}/items. Images stay Silo's relative
/api/v2/artwork paths, which SiloServer.buildUrl() makes absolute for Kodi.
"""

from concurrent.futures import ThreadPoolExecutor
from xml.etree import ElementTree

from .client import log
from .errors import SiloError
from .items import itemElements

# section_ids.CONTINUE_WATCHING_ID: Home merges the row with this identifier across servers
CONTINUE_WATCHING = 'continueWatching'
CONTINUE_WATCHING_TYPE = 'continue_watching'
NEXT_UP_TYPE = 'next_up'
# Rows Silo's web app draws wide; every other row is posters. Home's "Server's own" row style shows these shapes
# (lib/row_style.py).
WIDE_SECTION_TYPES = (CONTINUE_WATCHING_TYPE, NEXT_UP_TYPE)
# a Home row's own path, its <Hub> key: SiloServer.query() answers it for the row's See more grid
ROW_PATH = '/hubs/silo/'


def isNextUpRow(hubIdentifier):
    """Whether a row identifier is one of Silo's Next Up sections (hubElement() names them silo.<id>.next_up)."""
    prefix, suffix = 'silo.', '.' + NEXT_UP_TYPE
    hubIdentifier = str(hubIdentifier or '')
    return (
        hubIdentifier.startswith(prefix)
        and hubIdentifier.endswith(suffix)
        and len(hubIdentifier) > len(prefix) + len(suffix)
    )


def hubElement(section, key=None, *, use_total_when_finished=True):
    """One home section (with its items) as a Plex <Hub>; its key is the row's own path (SiloServer's route), the
    Home row's unless given."""
    items = itemElements(section.get('items'))
    if section.get('section_type') == NEXT_UP_TYPE:
        for elem in items:
            if not elem.get('siloItemSource'):
                elem.set('siloItemSource', NEXT_UP_TYPE)
    kinds = {e.get('type') for e in items}
    continueWatching = section.get('section_type') == CONTINUE_WATCHING_TYPE
    card_count = len(section.get('items') or ())
    # BaseHub.reset() recomputes more from offset + size < totalSize, so a row with has_more but no total_count
    # (Favorites, library rows) needs totalSize > len(items) to keep paging; once Hub.extend() fetches the next page,
    # _row() answers the retrievable total. A Home section's total_count can exceed its own item limit, so only its
    # explicit has_more means reading it without item_limit will return further cards.
    has_more = bool(section.get('has_more'))
    unanswered = 0
    if has_more or use_total_when_finished:
        unanswered = max(int(section.get('total_count') or 0) - card_count, int(has_more))
    total = len(items) + unanswered
    hub = ElementTree.Element(
        'Hub',
        {
            # the section id before its type: Home keys rows by getCleanHubIdentifier(), which strips trailing
            # numeric parts, and Silo's ids are numbers
            'hubIdentifier': (
                CONTINUE_WATCHING if continueWatching else f'silo.{section["id"]}.{section["section_type"]}'
            ),
            'title': section.get('title') or '',
            'type': kinds.pop() if len(kinds) == 1 else 'mixed',
            'size': str(len(items)),
            'totalSize': str(total),
            'more': '1' if unanswered else '0',
            'key': key or ROW_PATH + section['id'],
            'cardShape': 'ar16x9' if section.get('section_type') in WIDE_SECTION_TYPES else 'poster',
        },
    )
    hub.extend(items)
    return hub


def rowLimit(limit, capabilities, name):
    maximum = capabilities.get(name)
    return {'item_limit': min(limit, maximum)} if limit and maximum else None


def homeRows(client, count, continueWatchingCount, capabilities):
    """
    Home's rows in Silo's order, as <Hub> elements: count items each, continueWatchingCount for Continue Watching.
    include_items and item_limit are only sent when /api/v2/home/capabilities reports them. A row that fails is left
    out; a layout that fails raises its SiloError.
    """
    params = {}
    if capabilities.get('include_items_max'):
        params['include_items'] = capabilities['include_items_max']
    params.update(rowLimit(count, capabilities, 'row_item_limit_max') or {})
    layout = client.request('GET', '/api/v2/home/layout', params=params or None) or {}
    included = {s.get('id'): s for s in layout.get('included_sections') or []}

    sections = layout.get('sections') or []
    missing = []
    for section in sections:
        continueWatching = section.get('section_type') == CONTINUE_WATCHING_TYPE
        limit = continueWatchingCount if continueWatching and continueWatchingCount else count
        answer = included.get(section['id'])
        if answer is None or (answer.get('has_more') and limit and len(answer.get('items') or []) < limit):
            missing.append((section, limit))

    def fetch(job):
        section, limit = job
        try:
            answer = client.request(
                'GET', f'/api/v2/home/sections/{section["id"]}/items',
                params=rowLimit(limit, capabilities, 'row_item_limit_max'),
            )
            return section['id'], answer or {}
        except SiloError as e:
            log(f'home row {section.get("section_type")} failed: {e.status} {e.type}')
            return section['id'], None

    if missing:
        with ThreadPoolExecutor(max_workers=4, thread_name_prefix='silo-home') as pool:
            included.update(pool.map(fetch, missing))
    return [
        hubElement(dict(section, **included[section['id']]), use_total_when_finished=False)
        for section in sections
        if included[section['id']] is not None
    ]


def rowItems(client, sectionId):
    """Every card up to the Home section's own limit. Supplying item_limit can only reduce that window."""
    answer = client.request('GET', f'/api/v2/home/sections/{sectionId}/items')
    return itemElements((answer or {}).get('items'))
