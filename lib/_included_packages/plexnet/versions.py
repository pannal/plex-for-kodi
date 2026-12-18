"""Keep a viewer's file choice across sparse responses, fresh objects and reordered media."""

from lib.i18n import T

from . import util
from .serverdecision import DecisionFailure


def provider(server):
    name = getattr(server, 'sourceType', None)
    return name if name in ('jellyfin', 'silo') else 'plex'


def identity(media):
    return {'media': str(media.id), 'parts': [str(part.id) for part in media.parts]}


def scope(item):
    manager = getattr(util.INTERFACE, 'playbackManager', None)
    return (
        provider(item.server),
        getattr(item.server, 'uuid', None),
        getattr(manager, '_currentUserID', None),
        str(item.ratingKey),
    )


def manager_for(item):
    manager = getattr(util.INTERFACE, 'playbackManager', None)
    if manager and item.ratingKey and getattr(item.server, 'uuid', None) == manager._currentServerUUID:
        if manager._currentUserID:
            return manager
    return None


def select(item, media, part_index=0):
    for index, candidate in enumerate(item.media):
        candidate.set('selected', '1' if candidate is media else '')
        candidate.mediaIndex = index
    if part_index:
        item.setMediaChoice(media, partIndex=part_index)
    else:
        item.setMediaChoice(media)


def select_for_resume(item, media):
    """Honor the original timeline on this item without changing the profile's saved file."""
    select(item, media)
    item.versionScope = scope(item)
    item.automaticVersion = None
    item.resumeVersion = dict(identity(media), provider=provider(item.server))


def begin_selection(item):
    """A cached video can be opened again after a one-time resume choice."""
    if not vars(item).pop('resumeVersion', None):
        return
    saved = requested(item)
    media = resolve(item, saved) if saved else None
    if media:
        select(item, media)
    else:
        for candidate in item.media or ():
            candidate.set('selected', '')
        item.mediaChoice = None
        item.resetStreams()


def remember(item, media):
    if not media.parts:
        return False
    select(item, media)
    item.automaticVersion = None
    if not media.id:
        return False
    vars(item).pop('resumeVersion', None)
    item.versionScope = scope(item)
    manager = manager_for(item)
    if manager:
        manager(item, key='media_version', value=media.id)
        # requested() reads the item's own choice first: one kept from before mustn't outrank this
        item.manualVersion = None
    elif isinstance(media.parts, (list, tuple)):
        item.manualVersion = dict(identity(media), provider=provider(item.server))
    return True


def clear(item):
    vars(item).pop('resumeVersion', None)
    manager = manager_for(item)
    if manager:
        manager(item, kv_dict={'media_version': manager.glob.media_version})
    item.manualVersion = None
    item.automaticVersion = None
    for media in item.media:
        media.set('selected', '')
    item.mediaChoice = None
    item.resetStreams()


def requested(item):
    if getattr(item, 'TYPE', None) not in ('movie', 'episode'):
        return None
    if provider(item.server) == 'silo' and item.server.pinnedFiles.get(str(item.ratingKey)):
        return None
    if item.versionScope and item.versionScope != scope(item):
        return None
    choice = vars(item).get('resumeVersion') or getattr(item, 'manualVersion', None)
    if not choice:
        manager = manager_for(item)
        settings = manager(item) if manager else None
        choice = getattr(settings, 'media_version', None)
    if isinstance(choice, dict) and choice.get('media') and choice.get('provider') == provider(item.server):
        item.versionScope = scope(item)
        return choice
    # Earlier versions stored a single media ID per server, user and rating key.
    if isinstance(choice, (str, int)) and choice:
        item.versionScope = scope(item)
        return {'media': str(choice)}
    return None


def resolve(item, choice, required=False):
    matches = []
    for index, media in enumerate(item.media or ()):
        if str(media.id) != choice['media'] or not media.parts:
            continue
        parts = choice.get('parts')
        if parts and all(parts) and parts != identity(media)['parts']:
            continue
        if all(part.isAccessible() and part.isAvailable() for part in media.parts):
            media.mediaIndex = index
            matches.append(media)
    if len(matches) == 1:
        return matches[0]
    if required:
        raise DecisionFailure('version', T(35570, 'Saved version unavailable. Please choose another version.'))
    return None


def cache_put(cache, key, value, limit=64):
    """Keep value as key's newest entry in a small lookup cache, dropping the oldest entries past limit."""
    cache.pop(key, None)
    cache[key] = value
    while len(cache) > limit:
        cache.pop(next(iter(cache)))
    return cache
