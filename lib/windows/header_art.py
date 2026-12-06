"""Choose Home clock and wordmark colours from the artwork behind each."""
from collections import OrderedDict
import re
import statistics
import threading
import time
from urllib.parse import quote, parse_qsl, urlencode, urlsplit, urlunsplit

import requests
import xbmcvfs


def _linear(channel):
    v = channel / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


_LINEAR = tuple(map(_linear, range(256)))
# Equal contrast against pure black and white.
_CROSSOVER = (0.05 * 1.05) ** 0.5 - 0.05
_OUTLINE = ('outline', 'outline', '')
_MIN_HEADER_CONTRAST = 3.5
# The skin mask is at full opacity behind both labels and feathers beyond them.
# Precompute the transfer tables once. Kodi blends the tint in encoded RGB.
def _tint_channels(alpha, target):
    return tuple(_LINEAR[round((c * (255 - alpha) + target * alpha) / 255)] for c in range(256))


_TINT_LEVELS = [
    (('{:02X}000000'.format(alpha), 'white', _tint_channels(alpha, 0)),
     ('{:02X}FFFFFF'.format(alpha), 'black', _tint_channels(alpha, 255)))
    for alpha in (61, 82, 102)]
_TARGET_CONTRAST = 5.0


def _luminance(r, g, b, channels=_LINEAR):
    return 0.2126 * channels[r] + 0.7152 * channels[g] + 0.0722 * channels[b]


def _weak_contrast(luminances, ink):
    # Ignore isolated bright or dark specks. Inspect the dimmest tenth for black
    # lettering and the brightest tenth for white lettering.
    k = (len(luminances) - 1) // 10
    if ink == 'black':
        return (luminances[k] + 0.05) / 0.05
    return 1.05 / (luminances[-1 - k] + 0.05)


def _region_ink(values):
    ink = 'black' if statistics.median(values) > _CROSSOVER else 'white'
    other = 'white' if ink == 'black' else 'black'
    if _weak_contrast(values, ink) < _MIN_HEADER_CONTRAST <= _weak_contrast(values, other):
        return other
    return ink


def _clock_crosses_edge(area, width):
    """A two-tone band can cut through the digits even when both tones pass contrast."""
    if width < 3:
        return False
    luminances = [_luminance(*pixel) for pixel in area]
    for row in range(width, len(area), width):
        steps = [b - a for a, b in zip(luminances[row - width:row], luminances[row:row + width])]
        # A step in the same direction across most of the clock distinguishes
        # a horizontal border from isolated highlights and detail in the art.
        if max(sum(d >= 0.25 for d in steps), sum(d <= -0.25 for d in steps)) * 3 >= 2 * width:
            return True
    return False


def solidInk(rgb):
    if not re.fullmatch('[a-fA-F0-9]{6}', rgb or ''):
        return ''
    return 'black' if _luminance(*bytes.fromhex(rgb)) > _CROSSOVER else 'white'


def sampleURL(art):
    if not art:
        return ''
    url = urlsplit(art)
    if url.scheme not in ('http', 'https') or not url.path.endswith('/photo/:/transcode'):
        return ''
    params = dict(parse_qsl(url.query, keep_blank_values=True))
    params.update(width='96', height='54', format='ppm')
    return urlunsplit(url._replace(query=urlencode(params)))


def headerInk(data, y_scale=1.0):
    # Plex returns P6 with no padding between RGB rows. Consume exactly the header:
    # whitespace is also a valid first pixel byte.
    match = re.match(rb'P6\s+(\d{1,3})\s+(\d{1,3})\s+255(?:\r\n|\s)', data)
    if not match:
        return _OUTLINE
    w, h = map(int, match.groups())
    pixels = memoryview(data)[match.end():]
    if not w or not h or len(pixels) != 3 * w * h:
        return _OUTLINE

    # Kodi centre-crops to the 1280x720 hero, whose left edge is at screen x=640.
    scale = min(w / 1280, h / 720)
    left, top = (w - 1280 * scale) / 2, (h - 720 * scale) / 2

    def region(x1, x2):
        x1 = max(0, min(w - 1, round(left + x1 * scale)))
        x2 = min(w, max(x1 + 1, round(left + x2 * scale)))
        y1 = max(0, min(h - 1, round(top + 42 * y_scale * scale)))
        y2 = min(h, max(y1 + 1, round(top + 85 * y_scale * scale)))
        return [pixels[i:i + 3] for y in range(y1, y2)
                for i in range(3 * (y * w + x1), 3 * (y * w + x2), 3)], x2 - x1

    clock_area, clock_width = region(980, 1105)
    logo_area, _ = region(1127, 1220)
    regions = (clock_area, logo_area)
    values = [sorted(_luminance(*rgb) for rgb in area) for area in regions]
    clock, logo = inks = tuple(_region_ink(v) for v in values)
    contrast = [_weak_contrast(v, ink) for v, ink in zip(values, inks)]
    clear = min(contrast) >= 4.5
    if clear and clock == logo:
        if clock == 'black' and _clock_crosses_edge(clock_area, clock_width):
            return clock, logo, '66FFFFFF'  # 40% white over the edge and the texture behind the digits
        return clock, logo, ''

    # Prefer the lightest wash that gives both pieces of lettering a comfortable
    # margin. Keep the independent inks if forcing a match would reduce legibility.
    best = (min(contrast), (clock, logo, ''))
    for level in _TINT_LEVELS:
        common = []
        for tint, ink, channels in level:
            tinted = [sorted(_luminance(*rgb, channels=channels) for rgb in area) for area in regions]
            score = min(_weak_contrast(v, ink) for v in tinted)
            common.append((score, (ink, ink, tint)))
            split = min(_weak_contrast(v, original) for v, original in zip(tinted, inks))
            if split > best[0]:
                best = (split, (clock, logo, tint))
        score, appearance = max(common)
        if score >= _TARGET_CONTRAST:
            return appearance
        if clear:
            # A gentle wash can unify a header on similar midtones (e.g. blue sky).
            # Preserve a clear split across strongly different regions.
            return clock, logo, ''
        if score > best[0]:
            best = (score, appearance)
    return best[1]



def _measure(url, y_scale):
    with requests.get(url, stream=True, timeout=(2, 3), allow_redirects=False) as response:
        response.raise_for_status()
        data = bytearray()
        for chunk in response.iter_content(8192):
            data.extend(chunk)
            if len(data) > 32768:
                return _OUTLINE
    return headerInk(data, y_scale)


class HeaderArtSampler:
    """One bounded request at a time. Only the most recently selected art may update the header."""

    def __init__(self, write, y_scale):
        self.write = write
        self.y_scale = y_scale
        self.lock = threading.Lock()
        self.current = None
        self.pending = []
        self.inflight = None
        self.running = False
        self.cache = OrderedDict()
        self.ink = None

    def _publish(self, ink):
        if self.ink != ink:
            self.ink = ink
            self.write(ink)

    def select(self, art):
        url = sampleURL(art)
        with self.lock:
            if url and url == self.current:
                return
            self.current = url
            self.pending.clear()
            if not url:
                if art:
                    self._publish(_OUTLINE)
                return
            if url in self.cache:
                self.cache.move_to_end(url)
                self._publish(self.cache[url])
                return
            if self.ink in (None, _OUTLINE):
                self._publish(('white', 'white', ''))
            if url != self.inflight:
                self.pending.append(url)
                self._start()

    def prepare(self, neighbours):
        urls = [sampleURL(art) for art in neighbours]
        with self.lock:
            self.pending = [url for url in self.pending if url == self.current]
            for url in urls:
                if url and url not in (self.current, self.inflight) and url not in self.cache and url not in self.pending:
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
                ink = _measure(url, self.y_scale)
            except (OSError, requests.RequestException):
                ink = _OUTLINE
            with self.lock:
                self.inflight = None
                if ink != _OUTLINE:
                    self.cache[url] = ink
                    if len(self.cache) > 128:
                        self.cache.popitem(last=False)
                if url == self.current:
                    self._publish(ink)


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
