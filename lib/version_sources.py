"""Read-only version discovery. Only fetch streams for the title the viewer opened."""

from dataclasses import dataclass
from time import monotonic
from urllib.parse import quote

from plexnet import plexobjects, versions
from lib import util


@dataclass(frozen=True)
class Source:
    item: object
    media: object
    parts: tuple
    edition: str
    library: str
    library_id: str

    @property
    def edition_id(self):
        """Silo's stable key identifies a cut even when files use different display names."""
        if versions.provider(self.item.server) == 'silo' and self.media.get('editionKey'):
            return str(self.media.editionKey)
        return self.edition

    @property
    def key(self):
        return str(self.item.ratingKey), str(self.media.id), self.parts


def provided_edition(item, media):
    """The edition the server gives media, before a name the viewer gave it (Jellyfin's Versions menu)."""
    return str(media.get('editionTitle') or item.get('editionTitle') or media.get('editionKey') or '')


def sources(item, offline=False):
    """Playable files; offline=True: every file, offline or not (version_ranking.current_edition())."""
    result = []
    for media in item.media or ():
        if not media.parts or (not offline and any(not p.isAccessible() or not p.isAvailable() for p in media.parts)):
            continue
        edition = provided_edition(item, media)
        library = str(item.get('librarySectionTitle') or '')
        section = str(item.get('librarySectionID') or '')
        if versions.provider(item.server) == 'jellyfin':
            from lib import version_state

            key = (str(item.ratingKey), str(media.id), tuple(str(p.id) for p in media.parts))
            edition = version_state.get(item, 'label', key).get('name', edition)
        if versions.provider(item.server) == 'silo':
            section = str(media.get('libraryID') or '')
            library = str(media.get('libraryTitle') or '')
        result.append(Source(item, media, tuple(str(p.id) for p in media.parts), edition, library, section))
    return result


def agent_id(item):
    guid = str(item.get('guid') or '').partition('?')[0]
    if not guid or '://' not in guid or guid.startswith(('local://', 'jellyfin://')) or '.agents.none://' in guid:
        return ''
    return guid


# the legacy agent's GUIDs carry the same IDs as the modern one's
LEGACY_AGENTS = {'com.plexapp.agents.imdb': 'imdb'}


def external_ids(item):
    ids = {}
    agent, _, value = agent_id(item).partition('://')
    agent = LEGACY_AGENTS.get(agent, agent)
    if agent in ('imdb', 'tmdb', 'tvdb') and value:
        ids[agent] = value.lower()
    for name in ('imdb', 'tmdb', 'tvdb'):
        value = item.get('external_' + name)
        if value:
            ids[name] = str(value).lower()
    for entry in getattr(item, 'guids', ()) or ():
        name, _, value = str(entry.id).partition('://')
        if name in ('imdb', 'tmdb', 'tvdb') and value:
            ids[name] = value.lower()
    return ids


def compatible(left, right):
    common = left.keys() & right.keys()
    return bool(common) and all(left[k] == right[k] for k in common)


def same_title(left, right):
    if left.TYPE != right.TYPE or left.server is not right.server:
        return False
    a, b = external_ids(left), external_ids(right)
    if a.keys() & b.keys():
        return compatible(a, b)
    return bool(agent_id(left)) and agent_id(left) == agent_id(right)


def unverified(row):
    """A matched agent GUID the listing gave no external IDs for."""
    return bool(agent_id(row)) and not external_ids(row)


def answered(server, path, params):
    """PlexServer.query() answers None for a timeout or a lost connection: a failed lookup, not one without copies."""
    data = server.query(path, params=params)
    if data is None:
        raise ConnectionError('No answer for ' + path)
    return data


def plex_matches(item, cancelled):
    guid = agent_id(item)
    if not guid:
        return []
    libraries = getattr(item.server, 'librariesByUuid', None)
    library_ids = tuple(sorted(libraries)) if isinstance(libraries, dict) else ()
    key = versions.scope(item), library_ids, item.TYPE, guid, tuple(sorted(external_ids(item).items()))
    cache = vars(item.server).get('_versionMatches')
    if not isinstance(cache, dict):
        cache = {}
    cached = cache.get(key)
    if cached and monotonic() < cached[0]:
        return cached[1]
    guids = [guid] + [name + '://' + value for name, value in external_ids(item).items()]
    params = {'guid': ','.join(guids), 'type': plexobjects.SEARCHTYPES[item.TYPE], 'excludeFields': 'summary'}
    rows = plexobjects.listItems(item.server, '/library/all', data=answered(item.server, '/library/all', params))
    # A listed row has no child IDs and the server matched it by an ID: only the detail check can rule it out.
    keys = [str(row.ratingKey) for row in rows if row.ratingKey and (same_title(item, row) or unverified(row))]
    if not cancelled():
        # Only cache identities. Every open rechecks access and progress via the detail request.
        item.server._versionMatches = versions.cache_put(dict(cache), key, (monotonic() + 60, keys))
    return keys


def copies(item, cancelled):
    provider = versions.provider(item.server)
    if provider == 'silo' or item.TYPE not in ('movie', 'episode', 'show'):
        return []
    if provider == 'jellyfin':
        from jellynet.discovery_index import matches

        return matches(item, external_ids(item), cancelled, compatible)
    else:
        keys = plex_matches(item, cancelled)
    pending = list(dict.fromkeys(k for k in keys if k != item.ratingKey))
    found = []
    for start in range(0, len(pending), 32):
        if cancelled():
            return []
        batch = pending[start : start + 32]
        path = '/library/metadata/' + ','.join(quote(key, safe='') for key in batch)
        response = answered(item.server, path, {'checkFiles': 1, 'includeChapters': 1, 'includeMarkers': 1})
        for node in response:
            if node.get('ratingKey') not in batch or node.get('type') != item.TYPE:
                continue
            candidate = plexobjects.buildItem(item.server, node, None)
            if same_title(item, candidate):
                found.append(candidate)
    if item.TYPE == 'episode' and found and not cancelled():
        return verified_episodes(item, found, cancelled)
    return found


def same_series(first, other):
    return (
        same_title(first, other)
        and first.get('editionTitle') == other.get('editionTitle')
        and first.get('episodeOrdering') == other.get('episodeOrdering')
    )


def bind_series(episode, show):
    # a Jellyfin show bound to its copies' key (jellynet.discovery_index.bind_series()) passes it on
    episode.versionSeries = vars(show).get('versionSeries') or agent_id(show) or str(show.ratingKey)
    if vars(show).get('versionSeriesAliases'):
        episode.versionSeriesAliases = show.versionSeriesAliases
    episode.versionShowEdition = str(show.get('editionTitle'))
    episode.versionShowOrder = str(show.get('episodeOrdering'))


def verified_episodes(item, found, cancelled):
    keys = list(dict.fromkeys(str(ep.grandparentRatingKey) for ep in [item] + found if ep.grandparentRatingKey))
    if len(keys) < 2:
        return found
    shows = {}
    for start in range(0, len(keys), 32):
        if cancelled():
            return []
        batch = keys[start : start + 32]
        path = '/library/metadata/' + ','.join(quote(key, safe='') for key in batch)
        for node in item.server.query(path, params={'excludeFields': 'summary'}):
            if node.get('type') == 'show' and node.get('ratingKey') in batch:
                shows[node.get('ratingKey')] = plexobjects.buildItem(item.server, node, None)
    first = shows.get(item.grandparentRatingKey)
    if not first or cancelled():
        return []
    bind_series(item, first)
    verified = []
    accepted = [external_ids(first)]
    for ep in found:
        other = shows.get(ep.grandparentRatingKey)
        if other and same_series(first, other):
            # a sparse show matches two others that contradict each other
            ids = external_ids(other)
            if any(ids[k] != known[k] for known in accepted for k in ids.keys() & known.keys()):
                continue
            accepted.append(ids)
            bind_series(ep, first)
            verified.append(ep)
    return verified


class Lookup:
    """A lookup may outlive a window, library selection or signed-in viewer."""

    def __init__(self, item, cancelled=lambda: False):
        self.item = item
        self.scope = versions.scope(item)
        self.section = item.get('librarySectionID')
        self.cancelled = cancelled
        self.failed = False

    def stale(self):
        return (
            self.cancelled()
            or self.scope != versions.scope(self.item)
            or self.section != self.item.get('librarySectionID')
        )

    def run(self):
        if self.stale():
            return []
        available = sources(self.item)
        try:
            # Jellyfin's discovery index has verified a copy by the IDs it lists, which a row of Next Up may not carry
            verified = versions.provider(self.item.server) == 'jellyfin'
            for copy in copies(self.item, self.stale):
                if self.item.TYPE == 'episode' and not same_episode(self.item, copy, verified):
                    continue
                available.extend(sources(copy))
        except Exception as error:
            self.failed = True
            util.DEBUG_LOG('Version lookup failed ({})', type(error).__name__)
        if self.stale():
            return []
        return list({s.key: s for s in available}.values())


def same_episode(left, right, verified=False):
    if not verified and not same_title(left, right):
        return False
    if left.get('editionTitle') != right.get('editionTitle'):
        return False
    if left.get('versionShowEdition') != right.get('versionShowEdition'):
        return False
    if left.get('versionShowOrder') != right.get('versionShowOrder'):
        return False
    # an unknown season or number proves nothing (season 0, the specials, is known)
    for key in ('parentIndex', 'index'):
        if not left.get(key) or not right.get(key) or left.get(key) != right.get(key):
            return False
    if (left.get('indexEnd') or left.index) != (right.get('indexEnd') or right.index):
        return False
    for key in ('versionSeries', 'grandparentGuid', 'grandparentRatingKey'):
        a, b = left.get(key), right.get(key)
        if a and b:
            return a == b and not str(a).startswith('local://')
    return False


def discover(item):
    return Lookup(item).run()
