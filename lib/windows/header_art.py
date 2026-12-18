"""Choose Home clock and wordmark colours from the artwork behind each."""
from collections import OrderedDict
import hashlib
import json
import os
import tempfile
import re
import threading
import time
from urllib.parse import quote, parse_qsl, urlencode, urlsplit, urlunsplit

import requests
import xbmc
import xbmcvfs


def _linear(channel):
    v = channel / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


_LINEAR = tuple(map(_linear, range(256)))
_CROSSOVER = (0.05 * 1.05) ** 0.5 - 0.05
# A modest provisional wash while the actual artwork is being sampled.
_FALLBACK = ('white', 'white', '47000000')
_PPM_HEADER = re.compile(rb'P6\s+(\d{1,5})\s+(\d{1,5})\s+255(?:\r\n|\s)')
_MAX_PREFIX = 512 * 1024
# Coordinates in the 1280x720 hero, under the right-aligned clock and provider logo.
_BOX = (1000, 42, 1220, 85)
_WIDTH, _HEIGHT = 220, 43


def solidInk(rgb):
    if not re.fullmatch('[a-fA-F0-9]{6}', rgb or ''):
        return ''
    r, g, b = bytes.fromhex(rgb)
    light = .2126 * _LINEAR[r] + .7152 * _LINEAR[g] + .0722 * _LINEAR[b]
    return 'black' if light > _CROSSOVER else 'white'


def _box(width, height, y_scale):
    scale = min(width / 1280, height / 720)
    left, top = (width - 1280 * scale) / 2, (height - 720 * scale) / 2
    x1, y1, x2, y2 = _BOX
    x1 = max(0, min(width - 1, round(left + x1 * scale)))
    y1 = max(0, min(height - 1, round(top + y1 * scale * y_scale)))
    return (x1, y1, min(width, max(x1 + 1, round(left + x2 * scale))),
            min(height, max(y1 + 1, round(top + y2 * scale * y_scale))))


def _channels(alpha, target):
    return tuple(_LINEAR[round(v + (target - v) * alpha / 255)] for v in range(256))


_DARK = [(alpha, _channels(alpha, 0)) for alpha in (31, 51, 71, 92, 112, 133, 143, 153, 163)]
_LIGHT = _channels(41, 255)


def _region(rgb, bounds):
    """Sample every other pixel in 8x8 patches. Keep adjacent samples for the texture check."""
    left, top, right, bottom = bounds
    patches = []
    for y in range(top, bottom, 8):
        for x in range(left, right, 8):
            patch = []
            # Stagger the 4x4 grid so alternating one-pixel lines do not alias to a flat colour.
            for row in range(4):
                for col in range(4):
                    px = x + 2 * col + (row % 2)
                    py = y + 2 * row + (col % 2)
                    i = 3 * (py * _WIDTH + px)
                    patch.append(tuple(rgb[i:i + 3]))
            patches.append(patch)
    return patches


def _quality(patches, channels):
    light, dark = [], []
    edges = pairs = 0
    for patch in patches:
        values = [.05 + .2126 * channels[r] + .7152 * channels[g] + .0722 * channels[b] for r, g, b in patch]
        # All patches are four samples wide. Only compare horizontal/vertical neighbours.
        for i, current in enumerate(values):
            if i % 4:
                previous = values[i - 1]
                edges += current > 2 * previous or previous > 2 * current
            if i >= 4:
                previous = values[i - 4]
                edges += current > 2 * previous or previous > 2 * current
        pairs += 24  # 12 horizontal and 12 vertical neighbours per 4x4 patch
        values.sort()
        tail = len(values) // 5
        light.append(1.05 / values[-1 - tail])
        dark.append(values[tail] / .05)
    # Discount an isolated highlight, but not a branch or ridge crossing several patches.
    return sorted(light)[len(light) // 12], sorted(dark)[len(dark) // 12], edges / max(1, pairs)


def _clockBand(rgb):
    """Catch a horizontal artwork boundary crossing most digits, even on an otherwise quiet header."""
    previous = None
    for y in range(4, 41, 5):
        row = []
        for x in range(20, 104, 7):
            i = 3 * (y * _WIDTH + x)
            r, g, b = rgb[i:i + 3]
            row.append(.2126 * _LINEAR[r] + .7152 * _LINEAR[g] + .0722 * _LINEAR[b])
        if previous:
            steps = [b - a for a, b in zip(previous, row)]
            if max(sum(d >= .25 for d in steps), sum(d <= -.25 for d in steps)) * 3 >= 2 * len(row):
                return True
        previous = row
    return False


def _appearance(rgb):
    regions = [_region(rgb, (16, 10, 104, 34)), _region(rgb, (128, 2, 216, 42))]

    def scores(channels):
        a, b = (_quality(region, channels) for region in regions)
        return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2])

    white, black, detail = scores(_LINEAR)
    if white >= 4.5 and detail <= .10:
        return 'white', 'white', ''
    if black >= 6:
        if _clockBand(rgb) and detail <= .10:
            return 'black', 'black', '66FFFFFF'
        if detail <= .04:
            return 'black', 'black', ''
    # An already light, quiet image may need only a slight lift. Otherwise favour white,
    # including when the two control regions fall on different sides of a light/dark edge.
    consider_light_wash = black >= 4.5 and detail <= .04
    for alpha, channels in _DARK:
        if alpha == 112 and consider_light_wash:
            _, lifted, _ = scores(_LIGHT)
            if lifted >= 6:
                return 'black', 'black', '29FFFFFF'
        white, _, detail = scores(channels)
        if white >= 5 and detail <= .10:
            return 'white', 'white', '{:02X}000000'.format(alpha)
    return 'white', 'white', 'A3000000'


def _ppm_crop(data, match, box):
    width = int(match[1])
    x1, y1, x2, y2 = box
    crop = bytearray()
    for y in range(_HEIGHT):
        row = match.end() + 3 * width * (y1 + y * (y2 - y1) // _HEIGHT)
        if x2 - x1 == _WIDTH:
            crop.extend(data[row + 3 * x1:row + 3 * x2])
        else:
            for x in range(_WIDTH):
                i = row + 3 * (x1 + x * (x2 - x1) // _WIDTH)
                crop.extend(data[i:i + 3])
    return crop


def headerInk(data, y_scale=1.0):
    match = _PPM_HEADER.match(data)
    if match:
        w, h = map(int, match.groups())
        if w and h and len(data) == match.end() + 3 * w * h:
            return _appearance(_ppm_crop(data, match, _box(w, h, y_scale)))
    return _FALLBACK


def sampleURL(art):
    url = urlsplit(art or '')
    if url.scheme not in ('http', 'https') or not url.path.endswith('/photo/:/transcode'):
        return ''
    params = dict(parse_qsl(url.query, keep_blank_values=True))
    params.update(width='512', height='288', format='ppm')
    return urlunsplit(url._replace(query=urlencode(params)))


def _cachedCrop(art, y_scale):
    # Kodi uses the lower-case URL CRC in its thumbnail cache. Read an existing local
    # file only; opening image:// here could start another download on cold focus.
    stem = xbmc.getCacheThumbName(art).split('.')[0]
    base = xbmcvfs.translatePath('special://thumbnails/{}/{}'.format(stem[0], stem))
    for ext in ('.jpg', '.png'):
        if os.path.isfile(base + ext):
            from PIL import Image
            with Image.open(base + ext) as image:
                w, h = image.size
                if w * h <= 4 * 1024 * 1024:
                    return image.crop(_box(w, h, y_scale)).resize((_WIDTH, _HEIGHT)).convert('RGB').tobytes()


def _measure(art, y_scale):
    try:
        crop = _cachedCrop(art, y_scale)
    except (ImportError, OSError, ValueError, AttributeError):
        crop = None
    if crop:
        return _appearance(crop)
    url = sampleURL(art)
    if not url:
        return None
    # Stop after the last header scanline. At 512x288 the prefix is about 56 KiB.
    with requests.get(url, stream=True, timeout=(2, 3), allow_redirects=False) as response:
        response.raise_for_status()
        data = bytearray()
        match = box = None
        for chunk in response.iter_content(8192):
            data.extend(chunk)
            if match is None:
                match = _PPM_HEADER.match(bytes(data[:64]))
                if match is None:
                    if len(data) < 64:
                        continue
                    break
                w, h = map(int, match.groups())
                if not w or not h:
                    break
                box = _box(w, h, y_scale)
                needed = match.end() + 3 * w * box[3]
                if needed > _MAX_PREFIX:
                    break
            if len(data) >= needed:
                return _appearance(_ppm_crop(data, match, box))
    return None


class HeaderArtSampler:
    """One bounded request at a time. Only the most recently selected art may update the header."""

    # Give a cold Plex sample time to arrive before displaying that backdrop.
    # Failed requests publish the fallback immediately. A hung request cannot hold the view.
    HANDOFF_SECONDS = 2.5

    # Home and each detail window own separate samplers. A versioned artwork result
    # can be reused across them without retaining any window or server credentials.
    _session = OrderedDict()
    _session_lock = threading.Lock()

    def __init__(self, write, y_scale, cache_dir=None):
        self.write = write
        self.y_scale = y_scale
        self.lock = threading.Lock()
        self.current = None
        self.pending = []
        self.inflight = None
        self.running = False
        self.cache = OrderedDict()
        self.timer = None
        self.closed = False
        self.cache_path = os.path.join(cache_dir, 'header-contrast-v1.json') if cache_dir else None
        self.saved = OrderedDict()
        self.dirty = False
        if self.cache_path:
            try:
                with open(self.cache_path) as f:
                    for key, ink in json.load(f)[-128:]:
                        if (isinstance(key, str) and len(key) == 64 and len(ink) == 3 and
                                all(i in ('black', 'white') for i in ink[:2]) and
                                re.fullmatch(r'(?:[0-9A-F]{8})?', ink[2])):
                            self.saved[key] = tuple(ink)
            except (OSError, ValueError, TypeError, KeyError):
                pass

    def _versionedKey(self, art):
        url = urlsplit(art)
        if not url.path.endswith('/photo/:/transcode'):
            return None
        params = dict(parse_qsl(url.query))
        # Persist only versioned artwork. A new revision needs a fresh sample.
        if not re.search(r'/[0-9]+$', params.get('url', '')):
            return None
        params = sorted((k, v) for k, v in params.items() if k.lower() != 'x-plex-token')
        key = (url.hostname, url.port, url.path, params, self.y_scale)
        return hashlib.sha256(repr(key).encode()).hexdigest()

    def _share(self, key, ink):
        with self._session_lock:
            self._session[key] = ink
            self._session.move_to_end(key)
            if len(self._session) > 128:
                self._session.popitem(last=False)

    def _remember(self, url, ink, key):
        self.cache[url] = ink
        if len(self.cache) > 128:
            self.cache.popitem(last=False)
        if key:
            self._share(key, ink)
        if key and self.cache_path:
            self.saved[key] = ink
            self.saved.move_to_end(key)
            if len(self.saved) > 128:
                self.saved.popitem(last=False)
            self.dirty = True

    def _commit(self, appearance):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        self.write(self.current, appearance)

    def _fallback(self):
        with self.lock:
            if self.timer is threading.current_thread():
                self._commit(_FALLBACK)

    def close(self):
        with self.lock:
            if self.closed:
                return
            self.closed = True
            self.write = None
            self.current = None
            self.pending.clear()
            if self.timer:
                self.timer.cancel()
                self.timer = None

        # Flush once on Home exit, outside the focus path.
        if self.dirty:
            try:
                with tempfile.NamedTemporaryFile(mode='w', dir=os.path.dirname(self.cache_path), delete=False) as f:
                    path = f.name
                    json.dump(list(self.saved.items()), f)
                os.replace(path, self.cache_path)
            except OSError:
                if 'path' in locals():
                    try:
                        os.unlink(path)
                    except OSError:
                        pass

    def select(self, art):
        with self.lock:
            if self.closed or art == self.current:
                return
            self.current = art
            self.pending.clear()
            if not art or not art.startswith(('http://', 'https://')):
                self._commit(_FALLBACK)
                return
            key = self._versionedKey(art)
            if key in self.saved:
                self.saved.move_to_end(key)
                self._share(key, self.saved[key])
                self._commit(self.saved[key])
                return
            if art in self.cache:
                self.cache.move_to_end(art)
                self._commit(self.cache[art])
                return
            if key:
                with self._session_lock:
                    ink = self._session.get(key)
                if ink is not None:
                    self._commit(ink)
                    return
            # Keep the currently displayed artwork and header together until the next pair is ready.
            if self.timer:
                self.timer.cancel()
            self.timer = threading.Timer(self.HANDOFF_SECONDS if sampleURL(art) else 0.12, self._fallback)
            self.timer.daemon = True
            self.timer.start()
            if art != self.inflight:
                self.pending.append(art)
                self._start()

    def prepare(self, neighbours):
        urls = [art for art in neighbours if art and art.startswith(('http://', 'https://'))]
        with self.lock:
            if self.closed:
                return
            self.pending = [url for url in self.pending if url == self.current]
            for url in urls:
                if url in (self.current, self.inflight) or url in self.cache or url in self.pending:
                    continue
                key = self._versionedKey(url)
                if key:
                    with self._session_lock:
                        if key in self._session or key in self.saved:
                            continue
                self.pending.append(url)
            self._start()

    def _start(self):
        if self.pending and not self.running:
            self.running = True
            threading.Thread(target=self._run, name='Home header contrast', daemon=True).start()

    def _run(self):
        while True:
            with self.lock:
                if not self.pending:
                    self.running = False
                    return
                self.inflight = url = self.pending.pop(0)
            try:
                key = self._versionedKey(url)
                with self._session_lock:
                    ink = self._session.get(key)
                if ink is None:
                    ink = _measure(url, self.y_scale)
            except Exception:
                # A corrupt cached texture or a provider error must not strand the worker.
                ink = None
            with self.lock:
                self.inflight = None
                if self.closed:
                    self.running = False
                    return
                if ink is not None:
                    self._remember(url, ink, key)
                if url == self.current and (self.timer is not None or ink is not None):
                    self._commit(ink or _FALLBACK)


class HeroTexturePrefetch:
    """Warm the two neighbouring tiles in Kodi's disk cache, once the row rests."""

    REST = 0.15

    def __init__(self):
        self.condition = threading.Condition()
        self.pending = []
        self.prepared = OrderedDict()
        self.inflight = None
        self.running = False
        self.closed = False
        self.deadline = 0

    def prepare(self, textures):
        with self.condition:
            if self.closed:
                return
            pending = [url for url in dict.fromkeys(textures) if url and url.startswith(('http://', 'https://'))
                       and url != self.inflight and url not in self.prepared]
            if pending == self.pending:
                return
            self.pending = pending
            self.deadline = time.monotonic() + self.REST
            self.condition.notify()
            if pending and not self.running:
                self.running = True
                threading.Thread(target=self._run, name='Home hero textures', daemon=True).start()

    def close(self):
        with self.condition:
            self.closed = True
            self.pending.clear()
            self.condition.notify()

    def _run(self):
        while True:
            with self.condition:
                if not self.pending:
                    self.running = False
                    return
                remaining = self.deadline - time.monotonic()
                if remaining > 0:
                    self.condition.wait(remaining)
                    continue
                self.inflight = url = self.pending.pop(0)
            try:
                # Opening Kodi's image VFS populates its normal texture cache. No image bytes enter Python.
                handle = xbmcvfs.File('image://{}/'.format(quote(url, safe='')))
                try:
                    ready = handle.size() > 0
                finally:
                    handle.close()
            except (RuntimeError, OSError):
                ready = False
            with self.condition:
                self.inflight = None
                if ready:
                    self.prepared[url] = True
                    if len(self.prepared) > 128:
                        self.prepared.popitem(last=False)
