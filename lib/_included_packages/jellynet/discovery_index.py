"""Index allowed Jellyfin identities without loading artwork, streams or watch state."""

from time import monotonic
from urllib.parse import quote

from plexnet import plexobjects, versions

from . import detail, library
from .errors import JellyfinAuthError, JellyfinError

KINDS = {'movie': 'Movie', 'show': 'Series', 'episode': 'Episode'}


def ids(row):
    return {
        key.lower(): str(value).lower()
        for key, value in (row.get('ProviderIds') or {}).items()
        if key.lower() in ('tmdb', 'imdb', 'tvdb') and value
    }


def libraries(server, kind):
    views = server.client.get('/UserViews') or {}
    wanted = 'movies' if kind == 'Movie' else 'tvshows'
    return {
        str(view['Id']): view.get('Name', '')
        for view in views.get('Items') or []
        if view.get('Id') and library.collectionType(view) in (wanted, library.MIXED)
    }


def _read_parent(server, kind, parent, section, cancelled):
    """Page through one permitted library or matching show using identity fields only."""
    rows = {}
    offset = 0
    total = 0
    while not cancelled():
        response = (
            server.client.get(
                '/Items',
                params={
                    'parentId': parent,
                    'recursive': 'true',
                    'includeItemTypes': kind,
                    'collapseBoxSetItems': 'false',
                    'fields': 'ProviderIds',
                    'enableImages': 'false',
                    'enableUserData': 'false',
                    'startIndex': offset,
                    'limit': 500,
                },
            )
            or {}
        )
        page = response.get('Items') or []
        total = int(response.get('TotalRecordCount') or total)
        if not page:
            if offset < total:
                # an absent or empty page before the advertised total: never cache the rows read so far as complete
                raise ConnectionError('Incomplete Jellyfin index')
            break
        for row in page:
            identifiers = ids(row)
            if row.get('Type') != kind or not row.get('Id') or not identifiers:
                continue
            if kind == 'Episode' and row.get('SeriesId') and row['SeriesId'] != parent:
                continue
            layout = (row.get('EditionTitle') or '', row.get('DisplayOrder') or '')
            rows[str(row['Id'])] = (identifiers, section, layout if kind == 'Series' else parent)
        offset += len(page)
        if offset >= (total or offset):
            break
    else:
        return None  # cancelled part-way: never a complete listing, even if the lookup is live again
    return rows


def index(item, kind, sections, cancelled, series_id=None):
    server = item.server
    rows = {}
    # Serialize fills on this server so two open windows do not repeat the same cold scan.
    for section in sections:
        parent = series_id or section
        key = versions.scope(item)[:3], kind, parent, section
        with server._versionIndexLock:
            if cancelled():
                return {}
            cache = server._versionIndex
            cached = cache.pop(key, None)
            if not cached or monotonic() >= cached[0]:
                page = _read_parent(server, kind, parent, section, cancelled)
                if page is None or cancelled():
                    return {}
                cached = monotonic() + 300, page
            versions.cache_put(cache, key, cached)
            rows.update(cached[1])
    return rows


def series_keys(shows, sid, compatible):
    """Use the same local key whichever verified copy was opened first."""
    original = shows.get(sid)
    if not original:
        return ()
    keys = sorted(
        key for key, (values, _, layout) in shows.items() if layout == original[2] and compatible(original[0], values)
    )
    if not keys:
        return ()
    # A sparse ID must not bridge two shows with conflicting IDs: not only among the opened show's copies, but among
    # everything that would take the same key (a sparse show's key reaches the conflicting shows on both sides).
    first = shows[keys[0]][0]
    group = sorted(
        {key for key, (values, _, layout) in shows.items() if layout == original[2] and compatible(first, values)}
        | set(keys)
    )
    if any(not compatible(shows[a][0], shows[b][0]) for i, a in enumerate(group) for b in group[:i]):
        return ()
    return tuple(keys)


def bind_episode(item, keys, layout):
    item.versionSeries = keys[0]
    item.versionSeriesAliases = keys[1:]
    item.versionShowEdition, item.versionShowOrder = layout


def bind_series(show, copies, cancelled, compatible):
    """A show and its copies take the series key their episodes do (bind_episode()): the lowest copy's ID."""
    shows = index(show, 'Series', libraries(show.server, 'Series'), cancelled)
    keys = series_keys(shows, str(show.ratingKey), compatible)
    if len(keys) < 2 or cancelled():
        return
    for item in [show] + [copy for copy in copies if str(copy.ratingKey) in keys]:
        item.versionSeries = keys[0]
        item.versionSeriesAliases = keys[1:]


def bind_cached(items, compatible):
    """Read only published index pages. Never wait for a network fill on the GUI thread."""
    if not items:
        return
    scope = versions.scope(items[0])[:3]
    cache = vars(items[0].server).get('_versionIndex', {})
    shows: dict = {}
    # every library's series, not only these items': the key is the lowest ID among all copies, as matches() finds
    for (owner, kind, _, _), (expires, page) in cache.copy().items():
        if owner == scope and kind == 'Series' and expires > monotonic():
            shows.update(page)
    # compatible() needs an equal ID: only series sharing one can be copies, so the GUI thread compares just those
    by_id: dict = {}
    for sid, (values, _, _) in shows.items():
        for pair in values.items():
            by_id.setdefault(pair, set()).add(sid)
    found: dict = {}
    for item in items:
        sid = str(item.get('grandparentRatingKey'))
        if sid not in found:
            near = {other for pair in shows[sid][0].items() for other in by_id[pair]} if sid in shows else ()
            found[sid] = series_keys({key: shows[key] for key in near}, sid, compatible)
        keys = found[sid]
        # an empty display order is Jellyfin's default order, a layout like any other (matches() binds it too);
        # a page that held only some copies (Next Up) bound the lowest of those, not the key full discovery gives
        if len(keys) > 1:
            bind_episode(item, keys, shows[sid][2])


def _needs_stream_hydration(dto):
    """True when a matched playable DTO arrived without MediaStreams on its MediaSources."""
    if dto.get('Type') not in ('Movie', 'Episode'):
        return False
    sources = [s for s in (dto.get('MediaSources') or ()) if isinstance(s, dict)]
    top_streams = dto.get('MediaStreams')
    if not sources:
        return not top_streams
    if len(sources) == 1:
        return not sources[0].get('MediaStreams') and not top_streams
    return any(not s.get('MediaStreams') for s in sources)


def _hydrate_item(server, item_id, fallback):
    """Fetch the full single-item DTO for a matched copy missing MediaStreams."""
    try:
        full = (
            server.client.get(
                f'/Items/{quote(item_id, safe="")}',
                params={'fields': detail.DETAIL_FIELDS, 'enableUserData': 'true'},
            )
            or {}
        )
    except JellyfinAuthError:
        raise
    except JellyfinError:
        return fallback
    if isinstance(full, dict) and str(full.get('Id') or '') == item_id:
        return full
    return fallback


def matches(item, wanted, cancelled, compatible):
    kind = KINDS[item.TYPE]
    server = item.server
    sections = libraries(server, kind)
    if kind == 'Episode':
        shows = index(item, 'Series', sections, cancelled)
        original = shows.get(str(item.get('grandparentRatingKey')))
        if not original or cancelled():
            return []
        edition, order = original[2]
        if (item.get('versionShowOrder') and item.versionShowOrder != order) or (
            item.get('versionShowEdition') and item.versionShowEdition != edition
        ):
            return []
        series = series_keys(shows, str(item.get('grandparentRatingKey')), compatible)
        if not series:
            return []
        bind_episode(item, series, original[2])
        rows = {}
        for sid in series:
            section = shows[sid][1]
            if cancelled():
                return []
            rows.update(index(item, 'Episode', [section], cancelled, series_id=sid))
    else:
        rows = index(item, kind, sections, cancelled)
    if not wanted and item.ratingKey in rows:
        wanted = rows[item.ratingKey][0]
    if not wanted or cancelled():
        return []
    candidates = {
        key: section
        for key, (values, section, parent) in rows.items()
        if key != item.ratingKey and compatible(wanted, values)
    }
    result = []
    keys = list(candidates)
    for start in range(0, len(keys), 32):
        if cancelled():
            return []
        batch = keys[start : start + 32]
        response = (
            server.client.get(
                '/Items',
                params={
                    'ids': ','.join(batch),
                    'fields': detail.DETAIL_FIELDS,
                    'enableUserData': 'true',
                    'collapseBoxSetItems': 'false',
                    'includeItemTypes': kind,
                },
            )
            or {}
        )
        if cancelled():
            return []  # before anything is built: the conversion writes to the server's shared item cache
        for dto in response.get('Items') or []:
            key = str(dto.get('Id') or '')
            if key not in batch or dto.get('Type') != kind or not compatible(wanted, ids(dto)):
                continue
            if kind == 'Episode' and dto.get('SeriesId') != rows[key][2]:
                continue
            if _needs_stream_hydration(dto):
                if cancelled():
                    return []
                dto = _hydrate_item(server, key, dto)
                if cancelled():
                    return []
            section = candidates[key]
            root = detail.detailElement(
                dto,
                on_item=server._rememberItem,
                track_prefs=server.trackPrefs,
                section_id=section,
                section_title=sections[section],
            )
            if root is not None:
                candidate = plexobjects.buildItem(server, root, None)
                if kind == 'Episode':
                    bind_episode(candidate, series, original[2])
                result.append((candidate, ids(dto)))
    # Copies that disagree with each other are ambiguous even when each agrees with the opened title (it may have
    # only some of the IDs): which one is the copy is unknown, and their progress must not be pooled.
    return [
        candidate
        for candidate, values in result
        if not any(
            other is not candidate and any(values[k] != others[k] for k in values.keys() & others.keys())
            for other, others in result
        )
    ]
