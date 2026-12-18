"""Group only supplied cards from a known, non-curated row. No server requests here."""

from bisect import bisect_left

from jellynet.home import NEXT_UP_ID as JELLYFIN_NEXT_UP
from jellynet.lists import FAVORITES_HUB_ID as JELLYFIN_FAVORITES
from plexnet import versions, plexapp
from lib.i18n import T
from lib import version_progress
from lib import version_sources as sources, version_ranking as ranking, version_state as state

KINDS = ('movie', 'show', 'episode')
# rows that list the next episode of each show the viewer is watching
NEXT_UP_WORDS = ('nextup', 'next_up', 'ondeck')


def enabled(items, area):
    if not items:
        return False
    server = getattr(items[0], 'server', None)
    if area == 'watchlist':
        server = getattr(plexapp.SERVERMANAGER, 'selectedServer', None) or server
    return bool(server and ranking.enabled(server, area))


def keys(item):
    if getattr(item, 'TYPE', None) not in KINDS or not getattr(item, 'server', None):
        return []
    scope = versions.scope(item)[:3]
    if not scope[1]:
        return []
    parent: object = ''
    if item.TYPE == 'episode':
        parent = str(item.get('versionSeries') or item.get('grandparentGuid') or item.get('grandparentRatingKey'))
        if not parent or parent.startswith('local://'):
            return []
        if scope[0] == 'jellyfin' and item.get('versionSeries'):
            if not item.get('parentIndex') or not item.get('index'):
                return []
            parent = (
                parent,
                item.get('versionShowEdition'),
                item.get('versionShowOrder'),
                item.get('parentIndex'),
                item.get('index'),
                item.get('indexEnd') or item.get('index'),
                item.get('editionTitle'),
            )
    ids = sources.external_ids(item)
    guid = sources.agent_id(item)
    if guid:
        ids['guid'] = guid
    return [(scope, item.TYPE, parent, k, v) for k, v in ids.items()]


def members(item):
    return getattr(item, '__dict__', {}).get('searchCopies') or (item,)


def add_to_group(index, item):
    # Check every hidden copy, including IDs missing on the visible representative.
    aliases = {key for copy in members(item) for key in keys(copy)}
    matches = {id(index[key]): index[key] for key in aliases if key in index}
    group = next(iter(matches.values())) if len(matches) == 1 else []
    if not all(groupable(a, b) for old in group for a in members(old) for b in members(item)):
        group = []
    group.append(item)
    for alias in aliases:
        index.setdefault(alias, group)
    return group


def bind_episodes(items):
    """Give listed Jellyfin episodes the series key their cached copies share."""
    from jellynet.discovery_index import bind_cached

    episodes: dict = {}
    for item in items:
        if getattr(item, 'TYPE', None) == 'episode' and versions.provider(item.server) == 'jellyfin':
            episodes.setdefault(id(item.server), []).append(item)
    for rows in episodes.values():
        bind_cached(rows, sources.compatible)


def split(items):
    bind_episodes(items)
    slots = []
    index = {}
    for item in items:
        group = add_to_group(index, item)
        if len(group) == 1:
            slots.append(group)
    return slots


def groupable(first, other):
    matches = sources.same_episode if first.TYPE == 'episode' else sources.same_title
    if not matches(first, other):
        return False
    section = first.get('librarySectionID')
    if section and section == other.get('librarySectionID') and first.get('editionTitle') == other.get('editionTitle'):
        return first.ratingKey == other.ratingKey
    return True


def representative(items):
    saved = state.get(items[0], 'edition', state.title(items[0]))
    remembered = next((item for item in items if str(item.ratingKey) == saved.get('item')), None)
    if remembered and saved.get('manual'):
        return remembered, False
    resumed = [i for i in items if i.get('viewOffset').asInt()]
    if resumed:
        return max(resumed, key=lambda i: i.get('lastViewedAt').asInt()), False
    if remembered:
        return remembered, False
    for item in items:
        if not item.get('editionTitle'):
            return item, False
    return items[0], len({str(i.get('editionTitle')) for i in items}) > 1


def _clone(item, into=None):
    """A card for item; into: a card on screen, turned into item's card in place, so Home's tile keeps it."""
    if into is None:
        result = type(item)(item.data, initpath=item.initpath, server=item.server, container=item.container)
    else:
        result = into
        vars(result).clear()
        type(item).__init__(result, item.data, initpath=item.initpath, server=item.server, container=item.container)
    result.__dict__.update(vars(item))
    for cls in type(item).__mro__:
        for slot in getattr(cls, '__slots__', ()):
            if slot not in ('data', 'initpath', 'server', 'container'):
                try:
                    value = object.__getattribute__(item, slot)
                except AttributeError:
                    continue
                if value is not None:
                    setattr(result, slot, value)
    return result


def card(items):
    version_progress.cards(items)
    if len(items) == 1:
        return items[0]
    best, _ = representative(items)
    result = _clone(best)
    result.searchCopies = [best] + [i for i in items if i is not best]
    result.versionScopeCard = versions.scope(best)
    return result


def group(items, area):
    if not enabled(items, area):
        return items
    return [card(slot) for slot in split(items)]


def open_card(item):
    data = getattr(item, '__dict__', {})
    if not data.get('versionScopeCard'):
        return item
    if data['versionScopeCard'] != versions.scope(item):
        return None
    choices = data['searchCopies']
    best, ask = representative(choices)
    if ask:
        from lib.windows.dialog import showOptionsDialog

        options = {}
        for choice in choices:
            options.setdefault(str(choice.get('editionTitle')), choice)
        picked = showOptionsDialog(T(35548, 'Choose edition'), [(name, name) for name in options], non_playback=True)
        if picked not in options or versions.scope(item) != data['versionScopeCard']:
            return None
        best = options[picked]
        state.put(item, 'edition', state.title(item), {'edition': picked, 'item': str(best.ratingKey), 'manual': False})
    return best


def show_of(item):
    """The show an episode belongs to across its copies, else None. A Jellyfin library's series is one copy of the
    show (versionSeries: jellynet.home._nextUpElements()); a Plex show has one guid in every library."""
    if getattr(item, 'TYPE', None) != 'episode' or not getattr(item, 'server', None):
        return None
    series = str(item.get('versionSeries') or item.get('grandparentGuid') or '')
    if not series or series.startswith('local://'):
        return None
    return versions.scope(item)[:3], series, str(item.get('versionShowEdition')), str(item.get('versionShowOrder'))


def first_per_show(items, shown):
    """A next-up row's first episode of each show, in the server's order (the show watched last comes first). Copies
    of a show keep their own watched state, so a copy that is behind offers an episode already watched in another.
    The same episode from another copy stays: split() makes the two one card. shown: the row's cards on screen."""
    first = {}
    for item in shown:
        key = show_of(item)
        if key is not None:
            first.setdefault(key, (str(item.get('parentIndex')), str(item.get('index'))))
    kept = []
    for item in items:
        key = show_of(item)
        episode = str(item.get('parentIndex')), str(item.get('index'))
        if key is not None and first.setdefault(key, episode) != episode:
            continue
        kept.append(item)
    return kept


def area_for(hub, resume):
    name = str(getattr(hub, 'hubIdentifier', '')).lower()
    path = str(getattr(hub, 'key', '')).lower()
    if any(word in name + path for word in ('collection', 'playlist')):
        return None
    if resume:
        return 'continue'
    if getattr(hub, 'is_watchlist', False) is True or 'watchlist' in name:
        return 'watchlist'
    # Jellyfin's Latest endpoint is already scoped to one library.
    if name.startswith('jellyfin.home.') and name.endswith('.latest'):
        return None
    # Jellyfin's own rows across every library
    if name in (JELLYFIN_NEXT_UP, JELLYFIN_FAVORITES):
        return 'home'
    if name.startswith(
        (
            'home.movies.',
            'home.television.',
            'movie.',
            'tv.',
            'hub.movie.',
            'hub.show.',
            'hub.tv.',
            'home.virtual.',
            'silo.',
        )
    ) and any(
        word in name
        for word in (
            'recent',
            'latest',
            'released',
            'added',
            'popular',
            'trending',
            'toprated',
            'ondeck',
            'nextup',
            'next_up',
            'favorites',
        )
    ):
        return 'home'
    return None


def home(hub, items, resume, extend=False):
    area = area_for(hub, resume)
    if not area:
        return items
    # Count every raw row, grouped or not: the rail asks the server for the page after them.
    hub.versionOffset = (vars(hub).get('versionOffset', 0) if extend else 0) + len(items)
    if not enabled(items, area) or not any(getattr(i, 'TYPE', None) in KINDS for i in items):
        return items
    scope = versions.scope(items[0])[:3] if getattr(items[0], 'TYPE', None) in KINDS else None
    previous = vars(hub).get('versionCards', []) if extend and vars(hub).get('versionProfile') == scope else []
    hub.versionProfile = scope
    if any(word in str(getattr(hub, 'hubIdentifier', '')).lower() for word in NEXT_UP_WORDS):
        items = first_per_show(items, previous)
    added = []
    changed = []
    recarded = []
    earlier = {id(i) for i in previous}
    for slot in split(previous + list(items)):
        if id(slot[0]) in earlier:
            if len(slot) > 1:
                first = slot[0]
                originals = vars(first).get('searchCopies') or [_clone(first)]
                # a page can repeat a row already in the card
                known = {(versions.scope(m)[:3], str(m.ratingKey)) for m in originals}
                fresh = []
                for copy in slot[1:]:
                    ident = versions.scope(copy)[:3], str(copy.ratingKey)
                    if ident not in known:
                        known.add(ident)
                        fresh.append(copy)
                first.searchCopies = originals + fresh
                first.versionScopeCard = versions.scope(first)
                # the card already on screen takes its copies' newest progress, as card() gives a new one
                shown = first.viewOffset.asInt(), first.viewCount.asInt()
                version_progress.cards([first] + first.searchCopies)
                best, _ = representative(first.searchCopies)
                if best is not first.searchCopies[0]:
                    # a later copy is the one the card opens now (open_card()): the card becomes that copy's
                    copies = [best] + [i for i in first.searchCopies if i is not best]
                    _clone(best, into=first)
                    first.searchCopies = copies
                    first.versionScopeCard = versions.scope(best)
                    recarded.append(first)
                elif (first.viewOffset.asInt(), first.viewCount.asInt()) != shown:
                    changed.append(first)
        else:
            added.append(card(slot))
    hub.versionCards = previous + added
    # Home redraws these tiles' progress, and draws the re-carded ones again (HomeWindow._showHub())
    hub.versionChanged = changed
    hub.versionRecarded = recarded
    return added


class PagedCards:
    """Map compacted display positions back to server offsets, including unfetched pages."""

    def __init__(self, total):
        self.entries = [None] * total
        self.positions = list(range(total))

        self.visible = [False] * total
        self.index = {}
        self.first = {}
        self.loaded = set()
        self.next_start = 0
        self.capacity = total

    def update(self, start, items):
        self.entries[start : start + len(items)] = items
        incoming = list(range(start, start + len(items)))
        self.loaded.update(incoming)
        indexed = [self.entries[pos] for pos in self.loaded if self.entries[pos] and pos not in incoming]
        unbound = {id(item) for item in indexed if not item.get('versionSeries')}
        bind_episodes([item for item in self.entries if item])
        # a copy cached since an earlier page binds episodes that are already indexed under their old key
        rebound = any(item.get('versionSeries') for item in indexed if id(item) in unbound)
        if start < self.next_start or rebound:
            # An earlier page can change which item represents a group.
            self.positions = list(range(len(self.entries)))
            self.visible = [False] * len(self.entries)
            self.index.clear()
            self.first.clear()
            incoming = sorted(self.loaded)
        else:
            self.positions.extend(range(self.capacity, len(self.entries)))
            self.visible.extend([False] * (len(self.positions) - len(self.visible)))
        self.capacity = len(self.entries)
        self.next_start = max(self.next_start, start + len(items))
        changed = {}
        for pos in incoming:
            item = self.entries[pos]
            if not item:
                continue
            group = add_to_group(self.index, item)
            if len(group) == 1:
                self.first[id(group[0])] = pos
            else:
                slot = bisect_left(self.positions, pos)
                self.positions.pop(slot)
                self.visible.pop(slot)
            changed[self.first[id(group[0])]] = group
        for pos, group in changed.items():
            self.visible[bisect_left(self.positions, pos)] = card(group)
        return self.visible
