"""Small per-profile records. Source paths, credentials and display names stay out of keys."""

from collections import OrderedDict
import hashlib
import json
import os
import threading
from time import time

from kodi_six import xbmcvfs
from plexnet import versions
from lib import util, version_sources

MAX_RECORDS = 2000
_LOCK = threading.Lock()
_CACHE_KEY = None
_CACHE = None
_UNREADABLE = False  # the last _load() could not read an existing file (under _LOCK)


def _store_path():
    profile = util.translatePath(util.ADDON.getAddonInfo('profile'))
    return profile, os.path.join(profile, 'version_state.json')


def _file_stamp(path):
    try:
        st = os.stat(path)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _load():
    global _CACHE_KEY, _CACHE, _UNREADABLE
    _, path = _store_path()
    cache_key = (path, _file_stamp(path))
    if _CACHE_KEY == cache_key and _CACHE is not None:
        _UNREADABLE = False
        return _CACHE
    store = OrderedDict()
    if cache_key[1] is not None or xbmcvfs.exists(path):
        try:
            with xbmcvfs.File(path, 'r') as fh:
                raw = json.loads(fh.read() or '{}')
            if isinstance(raw, dict):
                for k, v in raw.items():
                    if isinstance(v, dict):
                        store[k] = v
        except (OSError, ValueError, TypeError):
            # unreadable is not empty: don't cache it, and put_all() must not write over the file
            _UNREADABLE = True
            return store
    _UNREADABLE = False
    _CACHE_KEY = cache_key
    _CACHE = store
    return store


def _save(store):
    """False when version_state.json couldn't be written: the store stays as it was."""
    global _CACHE_KEY, _CACHE
    profile, path = _store_path()
    payload = json.dumps(store)
    tmp = path + '.tmp'
    try:
        if profile and not xbmcvfs.exists(profile.rstrip('/\\') + os.sep):
            xbmcvfs.mkdirs(profile)
        with xbmcvfs.File(tmp, 'w') as fh:
            if not fh.write(payload):
                raise OSError('Incomplete version history write')
        # json.dumps uses ASCII escapes. Check the flushed bytes even when Kodi reports success.
        if os.path.getsize(tmp) != len(payload):
            raise OSError('Incomplete version history write')
        # Never truncate the live file as a fallback if an atomic replacement fails.
        os.replace(tmp, path)
    except (OSError, RuntimeError):
        util.DEBUG_LOG('Could not persist version_state.json')
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    _CACHE_KEY = (path, _file_stamp(path))
    _CACHE = store
    return True


def can_store(item):
    scope = versions.scope(item)
    return bool(getattr(item, 'ratingKey', None) and scope[1] and scope[2])


def key(item, kind, identity):
    if not can_store(item):
        return None
    data = [versions.scope(item)[:3], kind, identity]
    return 'version.' + hashlib.sha256(json.dumps(data).encode()).hexdigest()


def legacy_keys(item, kind, identity):
    """Earlier Jellyfin lookups used the opened library's series ID."""
    aliases = vars(item).get('versionSeriesAliases', ())
    if isinstance(aliases, str):  # from a listing's element (jellynet.home): comma-separated
        aliases = [sid for sid in aliases.split(',') if sid]
    for sid in aliases:
        if kind == 'tv':
            alternate = (sid,) + identity[1:]
        elif kind in ('edition', 'choice', 'progress'):
            media, identifier, parent = identity if kind == 'edition' else identity[0]
            alternate = (media, identifier, (sid,) + parent[1:])
            if kind != 'edition':
                alternate = (alternate, identity[1])
        else:
            return
        yield key(item, kind, alternate)


TITLED = ('choice', 'edition', 'progress')


def shared_keys(item, kind, identity):
    """The record under the item's other external IDs: a copy with fewer IDs (title() picks its first) shares one."""
    if kind not in TITLED:
        return
    titled = identity if kind == 'edition' else identity[0]
    for name, value in version_sources.external_ids(item).items():
        other = (titled[0], name + '://' + value, titled[2])
        if other[1] != titled[1]:
            yield key(item, kind, other if kind == 'edition' else (other,) + tuple(identity[1:]))


def _conflicts(ids, known):
    return bool(known and ids.keys() & known.keys() and not version_sources.compatible(ids, known))


def get(item, kind, identity):
    with _LOCK:
        return _get(_load(), item, kind, identity)


def _get(store, item, kind, identity):
    """get() from store, read under _LOCK."""
    name = key(item, kind, identity)
    if not name:
        return {}
    names = [name] + list(shared_keys(item, kind, identity)) + list(legacy_keys(item, kind, identity))
    ids = version_sources.external_ids(item)
    # a newer alias of a title with conflicting IDs doesn't hide this title's own record
    found = [
        (store[n].get('_at', 0), -i, n)
        for i, n in enumerate(names)
        if n in store and not _conflicts(ids, store[n].get('ids'))
    ]
    if not found:
        return {}
    # copies with different IDs keep the record under several keys: the newest write, else this key
    name = max(found)[2]
    store.move_to_end(name)
    return _plain(store[name])


def _plain(value):
    return {k: v for k, v in value.items() if k not in ('_bucket', '_at', '_of')}


def _put(store, item, kind, identity, value):
    """Apply one record to store; False when nothing changed."""
    name = key(item, kind, identity)
    if not name:
        return False
    kept = kind in ('choice', 'edition', 'label', 'tv')
    if isinstance(value, dict) and value:
        names = [name] + list(shared_keys(item, kind, identity))
        if kept and all(n in store and _plain(store[n]) == value for n in names):
            return False  # unchanged, and never evicted: no rewrite
        bucket = None
        if not kept:
            # Activity from another viewer must not evict this viewer's history or explicit preferences.
            scope = json.dumps(versions.scope(item)[:3]).encode()
            bucket = hashlib.sha256(scope).hexdigest()
        at = time()
        for n in names:
            store[n] = dict(value, _at=at)
            if n != name:
                store[n]['_of'] = name  # the same record under another ID: it counts once toward MAX_RECORDS
            store.move_to_end(n)
            if bucket:
                store[n]['_bucket'] = bucket
        if bucket:
            history = [k for k, v in store.items() if v.get('_bucket') == bucket]
            records = list(dict.fromkeys(store[k].get('_of', k) for k in reversed(history)))
            kept = set(records[:MAX_RECORDS])
            for expired in history:
                if store[expired].get('_of', expired) not in kept:
                    del store[expired]
        return True
    removed = None
    doomed = [name] + list(shared_keys(item, kind, identity)) + list(legacy_keys(item, kind, identity))
    ids = version_sources.external_ids(item)
    # cleared through another ID of the same title: its primary record and other aliases go too
    for old in list(doomed):
        primary = store.get(old, {}).get('_of')
        known = store.get(primary, {}).get('ids')
        if known and version_sources.compatible(ids, known):
            doomed.append(primary)
    doomed += [k for k, v in store.items() if v.get('_of') in doomed and k not in doomed]
    for old in doomed:
        removed = store.pop(old, removed)
    return removed is not None


def put(item, kind, identity, value):
    return put_all(item, [(kind, identity, value)])


def put_all(item, records):
    """Several records in one write: none of them is saved without the others. A record of another item names it
    first: (item, kind, identity, value). False when the write failed."""
    return _write(item, lambda store: records)


def _write(item, build):
    """The records build(store) gives, in one write. build reads them from the store this write replaces, under
    _LOCK: nothing written meanwhile is lost or decided on from an older copy."""
    with _LOCK:
        # Publish a new snapshot only after the write succeeds. Keep existing hashed keys readable.
        store = _load().copy()
        if _UNREADABLE:
            return
        changed = [_put(store, *(record if len(record) == 4 else (item,) + tuple(record))) for record in build(store)]
        if any(changed):
            return _save(store)
        return True


def title(item):
    ids = version_sources.external_ids(item)
    identifier = version_sources.agent_id(item) or next((k + '://' + v for k, v in ids.items()), str(item.ratingKey))
    parent = ''
    if item.TYPE == 'episode':
        parent = (
            str(
                item.get('versionSeries')
                or item.get('grandparentGuid')
                or item.get('grandparentRatingKey')
                or item.ratingKey
            ),
            str(item.get('versionShowEdition')),
            str(item.get('versionShowOrder')),
            str(item.get('parentIndex')),
            str(item.get('index')),
            str(item.get('indexEnd') or item.get('index')),
        )
    return item.TYPE, identifier, parent


def stale(record, item):
    """True when an item this record was written beside has another saved file now. Only a release that doesn't know
    these records changes that file without them, so the item's own choice is the newer one."""
    seen = record.get('seen')
    if not isinstance(seen, dict):
        return False
    for rating_key, media in seen.items():
        now = versions.saved_choice(item, rating_key)
        if now is not None and now != media:
            return True
    return False


def saved(item, edition):
    record = get(item, 'choice', (title(item), edition))
    if stale(record, item):
        return {}
    known = record.get('ids', {})
    ids = version_sources.external_ids(item)
    if ids.keys() & known.keys() and not version_sources.compatible(ids, known):
        return {}
    return record


def remember(source, manual, origin=None):
    """origin: the item the choice was made from, when it isn't the chosen file's."""
    item = source.item
    # the items' own saved files as these records are written (stale())
    seen = {str(i.ratingKey): versions.saved_choice(i) for i in (item, origin) if i is not None}
    seen = {k: v for k, v in seen.items() if v is not None}
    value = {}
    if manual:
        value = dict(
            versions.identity(source.media), item=str(item.ratingKey), ids=version_sources.external_ids(item), seen=seen
        )
    return put_all(
        item,
        [
            ('choice', (title(item), source.edition_id), value),
            (
                'edition',
                title(item),
                {
                    'edition': source.edition_id,
                    'manual': manual,
                    'item': str(item.ratingKey),
                    'ids': version_sources.external_ids(item),
                    'seen': seen,
                },
            ),
        ],
    )


def move_edition(source, new, label):
    """A Jellyfin file's edition label changed (the Versions menu): label, its record ({} clears it), and what its old
    edition files for this file - its history, its saved choice and the title's edition preference naming them - go
    in one write, so the new name never names records left under the old one. A saved choice of new that names
    another file stays, and so does this file's under the old name. Records of the old edition's other files stay,
    so files can be given editions apart. False when the write failed."""
    item, old = source.item, source.edition_id
    named, rating_key, media_id = title(item), str(item.ratingKey), str(source.media.id)

    def records(store):
        found = [('label', source.key, label)]
        if old == new:
            return found
        history = _get(store, item, 'progress', (named, old))
        if history.get('item') == rating_key and history.get('file') == media_id:
            if history.get('at', 0) > _get(store, item, 'progress', (named, new)).get('at', 0):
                found.append(('progress', (named, new), history))
            found.append(('progress', (named, old), {}))
            played = _get(store, item, 'played', rating_key)
            if played.get('edition') == old:
                found.append(('played', rating_key, dict(played, edition=new)))
        choice = _get(store, item, 'choice', (named, old))
        taken = _get(store, item, 'choice', (named, new))
        mine = (rating_key, media_id)
        # a choice new already has for another file stays the viewer's choice of that edition
        if (choice.get('item'), choice.get('media')) == mine and (
            not taken or (taken.get('item'), taken.get('media')) == mine
        ):
            found += [('choice', (named, new), choice), ('choice', (named, old), {})]
            preference = _get(store, item, 'edition', named)
            if preference.get('edition') == old:
                found.append(('edition', named, dict(preference, edition=new)))
        return found

    return _write(item, records)


def match(choices, record):
    for source in choices:
        if str(source.item.ratingKey) == record.get('item') and versions.resolve(source.item, record) is source.media:
            return source
    return None
