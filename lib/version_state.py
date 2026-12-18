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
    global _CACHE_KEY, _CACHE
    _, path = _store_path()
    cache_key = (path, _file_stamp(path))
    if _CACHE_KEY == cache_key and _CACHE is not None:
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
            pass
    _CACHE_KEY = cache_key
    _CACHE = store
    return store


def _save(store):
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
        return
    _CACHE_KEY = (path, _file_stamp(path))
    _CACHE = store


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


def get(item, kind, identity):
    name = key(item, kind, identity)
    if not name:
        return {}
    with _LOCK:
        store = _load()
        names = [name] + list(shared_keys(item, kind, identity)) + list(legacy_keys(item, kind, identity))
        found = [(store[n].get('_at', 0), -i, n) for i, n in enumerate(names) if n in store]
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
    for old in [name] + list(shared_keys(item, kind, identity)) + list(legacy_keys(item, kind, identity)):
        removed = store.pop(old, removed)
    return removed is not None


def put(item, kind, identity, value):
    put_all(item, [(kind, identity, value)])


def put_all(item, records):
    """Several records in one write: none of them is saved without the others."""
    with _LOCK:
        # Publish a new snapshot only after the write succeeds. Keep existing hashed keys readable.
        store = _load().copy()
        changed = [_put(store, item, kind, identity, value) for kind, identity, value in records]
        if any(changed):
            _save(store)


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


def saved(item, edition):
    record = get(item, 'choice', (title(item), edition))
    known = record.get('ids', {})
    ids = version_sources.external_ids(item)
    if ids.keys() & known.keys() and not version_sources.compatible(ids, known):
        return {}
    return record


def remember(source, manual):
    item = source.item
    value = {}
    if manual:
        value = dict(versions.identity(source.media), item=str(item.ratingKey), ids=version_sources.external_ids(item))
    put_all(
        item,
        [
            ('choice', (title(item), source.edition_id), value),
            ('edition', title(item), {'edition': source.edition_id, 'manual': manual, 'item': str(item.ratingKey)}),
        ],
    )


def match(choices, record):
    for source in choices:
        if str(source.item.ratingKey) == record.get('item') and versions.resolve(source.item, record) is source.media:
            return source
    return None
