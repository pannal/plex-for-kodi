"""Local edition history. Only the provider's normal playback session writes to the server."""

from time import time
from plexnet import versions
from lib.i18n import T
from lib import util, version_state as state, version_sources as sources


def duration(source):
    # the item's own runtime is the catalog's until the picker shows another presentation (reconcile() keeps it)
    catalog = vars(source.item).get('versionCatalogDuration')
    return source.media.duration.asInt() or catalog or source.item.duration.asInt()


def active(choices, item):
    local = [s for s in choices if s.item is item]
    if item.mediaChoice and item.mediaChoice.media:
        found = next((s for s in local if s.media.id == item.mediaChoice.media.id), None)
        if found:
            return found
    return local[0] if local else None


def chosen(item):
    """The item's chosen file, offline or not: Mark Played's reload can drop a choice whose file went offline. None:
    no choice names one of several files, so no one file's history is the item's."""
    choices = sources.sources(item, offline=True)
    if item.mediaChoice and item.mediaChoice.media:
        found = next((s for s in choices if s.media.id == item.mediaChoice.media.id), None)
        if found:
            return found
    return choices[0] if len(choices) == 1 else None


def mark(item):
    """Mark Played or Unplayed on an item no chosen file names (chosen()), or on a season or show: the provider's
    state after it outranks the earlier local history of every file under it (local(), timeline()). An item's mark
    is its title's, as its history is (record())."""
    if getattr(item, 'TYPE', None) in ('movie', 'episode', 'season', 'show') and state.can_store(item):
        state.put(item, 'marked', marked_key(item), {'at': time()})


def marked_key(item):
    return ['title', state.title(item)] if item.TYPE in ('movie', 'episode') else str(item.ratingKey)


def record(item, progress, source=None):
    if getattr(item, 'TYPE', None) not in ('movie', 'episode') or not state.can_store(item):
        return
    if isinstance(item.versionScope, tuple) and item.versionScope != versions.scope(item):
        return
    source = source or active(sources.sources(item), item)
    edition = source.edition_id if source else str(item.get('editionTitle'))
    completed = progress is True
    data = {
        'at': time(),
        'offset': 0 if completed else max(0, int(progress or 0)),
        'count': max(1, item.viewCount.asInt()) if completed else 0 if progress is False else item.viewCount.asInt(),
        'duration': duration(source) if source else item.duration.asInt(),
        'item': str(item.ratingKey),
        'file': str(source.media.id) if source else '',
        'parts': list(source.parts) if source else [],
        'ids': sources.external_ids(item),
    }
    records = [
        ('progress', (state.title(item), edition), data),
        ('played', str(item.ratingKey), {'edition': edition, 'at': data['at']}),
    ]
    layout = series_layout(item)
    if layout:
        records.append(('layout', str(item.get('grandparentRatingKey')), layout))
    state.put_all(item, records)


SERIES = ('versionSeries', 'versionShowEdition', 'versionShowOrder')


def series_layout(item):
    """The series identity an opened show gave its episode (version_sources.bind_series()): its edition and episode
    order are the show's own fields, which an episode listed on Home doesn't carry."""
    if getattr(item, 'TYPE', None) != 'episode' or not item.get('grandparentRatingKey'):
        return None
    found = vars(item)
    if not all(name in found for name in SERIES):
        return None
    return {name: str(found[name]) for name in SERIES}


def adopt_layout(item):
    """An episode card without its series identity takes the one playback recorded for its show (series_layout()), so
    it reads the progress filed under that identity."""
    if getattr(item, 'TYPE', None) != 'episode' or any(name in vars(item) for name in SERIES):
        return
    show = item.get('grandparentRatingKey')
    layout = state.get(item, 'layout', str(show)) if show else {}
    if all(isinstance(layout.get(name), str) for name in SERIES):
        for name in SERIES:
            setattr(item, name, layout[name])


def local(item, edition):
    data = state.get(item, 'progress', (state.title(item), edition))
    ids = sources.external_ids(item)
    known = data.get('ids', {})
    if ids.keys() & known.keys() and not sources.compatible(ids, known):
        return {}
    stamp = marked(item)
    if data and stamp and data.get('at', 0) <= stamp:
        return {}
    return data


def marked(item):
    """When the item, or an episode's season or show, was last marked played or unplayed here (mark()); 0: never."""
    keys = [marked_key(item)]
    if getattr(item, 'TYPE', None) == 'episode':
        keys += [str(key) for key in (item.get('parentRatingKey'), item.get('grandparentRatingKey')) if key]
    return max(state.get(item, 'marked', key).get('at', 0) for key in keys)


def marks(item):
    return item.viewOffset, item.viewCount, item.lastViewedAt


def server(item):
    """The provider's cursor: from before move() put the item on another file's timeline, until something else (a
    reload, playback) sets these values again."""
    saved = vars(item).get('versionServerCursor')
    if saved and all(value is ours for value, ours in zip(marks(item), saved[1])):
        return dict(saved[0])
    return {
        'item': str(item.ratingKey),
        'at': item.lastViewedAt.asInt(),
        'duration': item.duration.asInt(),
        'offset': item.viewOffset.asInt(),
        'count': item.viewCount.asInt(),
        'file': '',
    }


def same_file(source, data):
    # a history from before the part IDs were kept is unverified, not exact
    parts = tuple(data.get('parts') or ())
    return data['item'] == str(source.item.ratingKey) and data['file'] == str(source.media.id) and parts == source.parts


def transferable(length, data):
    if not data.get('offset'):
        return True
    other = data.get('duration')
    return bool(length and other and abs(length - other) < 60000 and data['offset'] < length)


def move(item, **values):
    cursor = server(item)
    for name, value in values.items():
        item.set(name, value)
    item.versionServerCursor = cursor, marks(item)


def moved(item):
    """What move() set on item, while nothing else has set those values since; else {}."""
    saved = vars(item).get('versionServerCursor')
    if saved and all(value is ours for value, ours in zip(marks(item), saved[1])):
        return dict(zip(('viewOffset', 'viewCount', 'lastViewedAt'), (str(value) for value in saved[1])))
    return {}


def apply(item, data):
    move(item, viewOffset=data['offset'], viewCount=data['count'], lastViewedAt=int(data['at']))


def card_edition(item):
    """The edition record() files this item's progress under; None: its files are of several editions."""
    editions = {s.edition_id for s in sources.sources(item)}
    if len(editions) > 1:
        return None
    return editions.pop() if editions else str(item.get('editionTitle'))


def cards(items):
    """Use lightweight listing data only. Leave conflicting or uncertain timelines alone."""
    buckets = {}
    for item in items:
        if getattr(item, 'TYPE', None) in ('movie', 'episode') and state.can_store(item):
            adopt_layout(item)
            edition = card_edition(item)
            if edition is not None:
                buckets.setdefault(edition, []).append(item)
    for edition, group in buckets.items():
        latest = max([local(i, edition) for i in group] + [server(i) for i in group], key=lambda d: d.get('at', 0))
        if latest.get('at'):
            for item in group:
                if transferable(item.duration.asInt(), latest):
                    apply(item, latest)


def reconcile(choices):
    """Capture each server cursor before applying anything to a shared multi-cut item."""
    timelines = {}
    seen = set()
    for source in choices:
        item = source.item
        if id(item) in seen:
            continue
        seen.add(id(item))
        vars(item).setdefault('versionCatalogDuration', item.duration.asInt())
        local_choices = [s for s in choices if s.item is item]
        last_file = str(item.get('lastFileID') or '')
        matched = next((s for s in local_choices if last_file and last_file in s.parts), None)
        original = matched or local_choices[0]
        prior = state.get(item, 'played', str(item.ratingKey))
        if prior and not last_file:
            original = next((s for s in local_choices if s.edition_id == prior['edition']), original)
        data = server(item)
        data.update(file=str(original.media.id), parts=list(original.parts), duration=duration(original))
        if last_file and not matched:
            # the provider's file is gone: no other file's timeline is its
            original = None
        elif not last_file:
            # no file named: the one played here last, else the edition's only one; of several, none in particular,
            # measured on the catalog's runtime (confirm() asks before it moves to a file of another runtime)
            mine = local(item, original.edition_id)
            same = [s for s in local_choices if s.edition_id == original.edition_id]
            played = next((s for s in same if mine and same_file(s, mine)), None)
            if played:
                original = played
                data.update(file=str(played.media.id), parts=list(played.parts), duration=duration(played))
            elif len(same) > 1:
                data.update(file='', parts=[], duration=vars(item)['versionCatalogDuration'] or duration(original))
        if original:
            timelines.setdefault(original.edition_id, []).append(data)
        for edition in {s.edition_id for s in local_choices}:
            saved = local(item, edition)
            if saved:
                timelines.setdefault(edition, []).append(saved)
    for source in choices:
        item = source.item
        history = timelines.get(source.edition_id, [])
        newest = max(history, key=lambda d: d['at'], default=None)
        if newest and not newest['at']:
            # Without activity dates a unique live cursor is stronger than server order.
            live = [d for d in history if d['offset']]
            newest = live[0] if len(live) == 1 else next((d for d in history if same_file(source, d)), None)
        if not newest:
            newest = dict(server(item), offset=0, count=0, at=0)
        vars(item).setdefault('versionTimelines', {})[source.key] = newest
        if active(choices, item) is source:
            activate(source)


def timeline(source):
    previous = vars(source.item).get('versionTimelines', {}).get(source.key)
    stamp = marked(source.item)
    if previous and stamp and previous.get('at', 0) <= stamp:
        previous = None  # read before a Mark Played or Unplayed (mark()): the provider's state after it applies
    latest = local(source.item, source.edition_id)
    if latest and (not previous or latest['at'] > previous['at']):
        return latest
    return previous


def activate(source):
    data = timeline(source)
    if not data:
        return
    if same_file(source, data) or transferable(duration(source), data):
        apply(source.item, data)
    else:
        # the offset waits for confirm(); the watched state and its date don't
        apply(source.item, dict(data, offset=0))


def confirm(source, choices, dialog):
    # an answer given for another file doesn't carry over (Play reads it: PrePlayWindow.playVideo())
    for choice in choices:
        vars(choice.item).pop('versionConfirmed', None)
    data = timeline(source)
    if not data or same_file(source, data) or transferable(duration(source), data):
        activate(source)
        return source
    original = next((s for s in choices if s.edition_id == source.edition_id and same_file(s, data)), None)
    rows = [('original', T(35549, 'Use the original file'))] if original else []
    if not duration(source) or data['offset'] < duration(source):
        rows.append(('resume', T(35534, 'Resume at {}').format(util.timeDisplay(data['offset']))))
    rows.append(('restart', T(35550, 'Start from the beginning')))
    answer = dialog(T(35551, 'Runtime differs. Choose where to start'), rows, non_playback=True)
    if answer == 'original' and original:
        activate(original)
        # resume it: a generated episode queue starts at 0 otherwise (PlexPlayer.playVideoPlaylist())
        original.item.versionConfirmed = bool(data['offset'])
        return original
    if answer not in ('resume', 'restart'):
        return None
    apply(source.item, dict(data, offset=data['offset'] if answer == 'resume' else 0))
    source.item.versionConfirmed = answer == 'resume'
    return source
