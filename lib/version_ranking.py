"""Choose a playable file within one edition. Leave delivery and transcoding to the player."""

import hashlib
import json
import re

from plexnet import util as pn, versions
from lib.i18n import T
from lib import util, version_sources

CRITERIA = {
    'resolution': T(35501, 'Resolution'),
    'audio': T(35502, 'Audio format'),
    'hdr': T(35503, 'HDR format'),
    'library': T(35504, 'Preferred library'),
}
RESOLUTIONS = {'4k': '4K', '1440': '1440p', '1080': '1080p', '720': '720p', 'sd': 'SD'}
AUDIO = {
    **pn.AUDIO_CODECS_VERB,
    'dtsma': 'DTS-HD MA',
    'dtshra': 'DTS-HD HRA',
    'dtsx': 'DTS:X',
    'truehdatmos': 'TrueHD Atmos',
    'eac3atmos': 'EAC3 Atmos',
}
HDR = {
    'SDR': 'SDR',
    'HDR10': 'HDR10',
    'HDR10+': 'HDR10+',
    'HLG': 'HLG',
    'dv5': 'DV P5',
    'dv7': 'DV P7',
    'dv81': 'DV P8.1',
    'dv82': 'DV P8.2',
    'dv84': 'DV P8.4',
    'dv': 'DV (other or unknown profile)',
}
GROUPS = {
    'master': T(35505, 'Group versions across libraries'),
    'home': T(35506, 'Home'),
    'continue': T(35507, 'Continue Watching'),
    'search': T(35508, 'Search'),
    'movie': T(35509, 'Movie details'),
    'show': T(35510, 'Shows and seasons'),
    'episode': T(35511, 'Episode details'),
    'person': T(35512, 'Filmography'),
    'watchlist': T(35513, 'Watchlist'),
}


def storage_key(server):
    profile = getattr(getattr(pn.INTERFACE, 'playbackManager', None), '_currentUserID', None)
    scope = (versions.provider(server), str(getattr(server, 'uuid', '') or ''), str(profile or ''))
    return 'versions.' + hashlib.sha256(json.dumps(scope).encode()).hexdigest()


def read(server):
    try:
        data = json.loads(util.getSetting(storage_key(server), '{}'))
        return data if isinstance(data, dict) else {}
    except (TypeError, ValueError):
        return {}


def save(server, prefs):
    util.setSetting(storage_key(server), json.dumps(prefs))


def enabled(server, area):
    disabled = read(server).get('ungrouped', [])
    return 'master' not in disabled and area not in disabled


def order(prefs):
    result = [k for k in prefs.get('order', []) if k in CRITERIA]
    return list(dict.fromkeys(result + list(CRITERIA)))


def resolution(media):
    value = str(media.get('resolutionClass') or media.get('videoResolution') or '').lower().rstrip('pi')
    if value in RESOLUTIONS:
        return value
    if value == '2160':
        return '4k'
    if not value:
        value = str(media.get('height') or '')
    if value.isdigit():
        height = int(value)
        if not height:
            return ''
        for bound, label in ((1800, '4k'), (1200, '1440'), (800, '1080'), (600, '720')):
            if height >= bound:
                return label
        return 'sd'
    return ''


# DTS:X however it's spelt: ffmpeg's 'DTS-HD MA + DTS:X (IMAX)' profiles, 'DTS-X', 'dtsx' (not 'DTS XLL')
DTS_X = re.compile(r'dts[\s:_-]?x\b')


def audio_format(stream, inferred=False):
    if not stream:
        return ''
    codec = str(stream.codec).lower()
    profile = str(stream.profile).lower()
    if codec in ('dca', 'dts', 'dca-ma', 'dts-hra', 'dts-hd'):
        if DTS_X.search(profile) or DTS_X.search(stream.title.lower()):
            return 'dtsx'
        if profile in ('ma', 'dts-hd ma') or codec == 'dca-ma':
            return 'dtsma'
        if profile in ('hra', 'dts-hd hra') or codec == 'dts-hra':
            return 'dtshra'
        return 'dca'
    if codec in ('truehd', 'eac3'):
        if 'atmos' in (profile + ' ' + stream.title.lower()) or profile == 'joc':
            return codec + 'atmos'
        if inferred and 'atmos' in stream.translateAudioCodec().lower():
            return codec + 'atmos'
    return codec if codec in AUDIO else ''


def ranges(stream):
    if not stream:
        return ()
    label = str(stream.videoRangeType).lower()
    profile = str(stream.DOVIProfile)
    base = str(stream.DOVIBLCompatID)
    values = []
    if profile or stream.DOVIPresent.asBool() or label.startswith('dovi'):
        name = 'dv' + profile + (base if profile == '8' else '')
        values.append(name if name in HDR else 'dv')
    if stream.HDR10PlusPresent.asBool() or 'hdr10plus' in label or 'hdr10+' in label:
        values.append('HDR10+')
    if 'hdr10' in label or stream.colorTrc == 'smpte2084' or profile == '7' or base == '1':
        values.append('HDR10')
    elif 'hlg' in label or stream.colorTrc == 'arib-std-b67' or base == '4':
        values.append('HLG')
    elif 'sdr' in label or base == '2' or stream.colorTrc == 'bt709':
        values.append('SDR')
    return tuple(values)


def values(source, criterion, origin='', inferred=False):
    part = source.media.parts[0]
    if criterion == 'resolution':
        value = resolution(source.media)
    elif criterion == 'audio':
        value = audio_format(part.getSelectedStreamOfType(2), inferred)
    elif criterion == 'hdr':
        return ranges(part.getSelectedStreamOfType(1))
    else:
        value = source.library_id
        if value and value == origin:
            return (value, '@opened')
    return (value,) if value else ()


def weight(source, criterion, prefs, origin):
    found = values(source, criterion, origin, prefs.get('inferred', False))
    if not found:
        return None
    groups = prefs.get(criterion, [])
    if not groups and criterion == 'resolution':
        groups = [[r] for r in RESOLUTIONS]
    for i, group in enumerate(groups):
        if any(value in group for value in found):
            return i
    return len(groups)


def video_rate(source):
    stream = source.media.parts[0].getSelectedStreamOfType(1)
    try:
        return int(stream.bitrate or 0) if stream else 0
    except (ValueError, TypeError):
        return 0


def rank(choices, prefs, origin='', preferences=()):
    remaining = list(choices)
    if not remaining:
        return None, T(35514, 'No playable file')
    if len(remaining) == 1:
        return remaining[0], T(35515, 'Only file')
    enabled_order = [k for k in order(prefs) if k not in prefs.get('disabled', [])]
    if not enabled_order:
        # PlexMedia.get reads the original response. isSelected also reflects later local choices.
        for source in remaining:
            if source.item is remaining[0].item and source.media.get('selected') in ('1', 'true'):
                return source, T(35517, 'Server default')
        return remaining[0], T(35516, 'Server order')
    for preference in preferences:
        for key in enabled_order:
            wanted = preference.get(key)
            if not wanted:
                continue
            subset = [s for s in remaining if wanted in values(s, key, origin, prefs.get('inferred', False))]
            if subset:
                remaining = subset
            if len(remaining) == 1:
                return remaining[0], CRITERIA[key]
    for key in enabled_order:
        weights = [weight(s, key, prefs, origin) for s in remaining]
        if None in weights or len(set(weights)) < 2:
            continue
        best = min(weights)
        remaining = [s for s, w in zip(remaining, weights) if w == best]
        if len(remaining) == 1:
            return remaining[0], CRITERIA[key]
    if versions.provider(remaining[0].item.server) == 'silo':
        return remaining[0], T(35516, 'Server order')
    codecs = {s.media.get('videoCodec') for s in remaining}
    if len(codecs) == 1 and all(codecs) and all(video_rate(s) > 0 for s in remaining):
        best_rate = max(video_rate(s) for s in remaining)
        remaining = [s for s in remaining if video_rate(s) == best_rate]
        if len(remaining) == 1:
            return remaining[0], T(35518, 'Video bitrate')
    return remaining[0], T(35516, 'Server order')


def current_edition(choices, item):
    current = item.mediaChoice
    local = [s for s in choices if s.item is item]
    if not local:
        # its own files are offline: the same cut from another library
        local = version_sources.sources(item, offline=True)
    if not local:
        return []
    edition = next(
        (s.edition_id for s in local if current and current.media and current.media.id == s.media.id),
        local[0].edition_id,
    )
    return [source for source in choices if source.edition_id == edition]


def apply_automatic(choices, preferences=()):
    if not choices:
        return None
    item = choices[0].item
    if versions.requested(item) or (
        versions.provider(item.server) == 'silo' and item.server.pinnedFiles.get(str(item.ratingKey))
    ):
        return None
    eligible = current_edition(choices, item)
    best, _ = rank(eligible, read(item.server), choices[0].library_id, preferences)
    if best:
        best.item.versionScope = versions.scope(best.item)
        best.item.automaticVersion = versions.identity(best.media)
        versions.select(best.item, best.media)
    return best
