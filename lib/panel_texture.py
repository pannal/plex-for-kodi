# coding=utf-8
"""
The Modern (2027) theme's colour panel (includes/background_panel.xml.tpl): the whole panel as one small generated texture,
which Kodi stretches over the screen with bilinear filtering. One opaque draw, and the falloff is code rather than a
mask asset.

The look is that of Plex's own apps: each corner's weight is 1 - distance / 0.95 in screen-normalised coordinates,
so a colour fades out 95% of the way across; starting from black, the colour is pulled towards the bottom right,
bottom left, top right and top left corners by their weights, in that order. The grid is fine enough that the GPU's
bilinear stretch shows no creases where its straight lines meet. The corner colours arrive already toned
(util.backgroundPanelCorners(), util.softPanelValue()).

The hero art goes over it through a cut-out of its own (masks/hero-art-cutout.png,
includes/default_background.xml.tpl), so wherever there's no art - none, still loading, mid-fade - this panel is
what shows.

Files go to the add-on's profile, named for their colours, so the same item reuses its file; Kodi loads them like
any other image (not through its texture cache: the template's image isn't background="true", and setImage() is
told not to cache). Old ones are pruned once per run.

The dither (masks/panel-dither.png) goes on one of three ways, whichever the box can do (mode()):
- KODI: Kodi dithers textures itself (System.SupportsTextureDither, the template's dither="true"): its fine ordered
  dither on this texture as it is.
- BAKE: Pillow multiplies the dither into one full-size image (bake()), which windows paint once the focus rests
  (kodigui.BaseWindow.PANEL_REST): a single plain draw, where the diffuse has Kodi multiply two textures over the whole
  screen on every frame - at 4K too slow for a steady frame rate on boxes like the Mali-G52's.
- CLASSIC: neither: the template's diffuse, as before.
"""
from __future__ import absolute_import

import collections
import hashlib
import math
import os
import struct
import tempfile
import threading
import time
import weakref
import zlib

from kodi_six import xbmc

from . import util

# The grid Kodi stretches: 60px between samples at 1080p, fine enough that the bilinear stretch of the cone-shaped
# falloff shows no creases
GRID_WIDTH = 32
GRID_HEIGHT = 18
# 1 / 0.95: a corner's colour is gone 95% of the way across
REACH = 1.052631
# The mean of masks/panel-dither.png, the multiplying dither the template draws this texture through: the colours are
# lifted by its inverse so the dither leaves the panel's brightness where it was.
DITHER_MEAN = 0.9649937269274994
# Bump when the texture's maths changes, so no old file is reused for the same colours
VERSION = 3

# Pruned once per run, oldest first, when the folder holds more than PRUNE_ABOVE
PRUNE_ABOVE = 400
PRUNE_TO = 200

# The ways the dither goes on (mode())
KODI = 'kodi'
BAKE = 'bake'
CLASSIC = 'classic'
NONE = 'none'  # no dither at all: Settings > User Interface, Increase responsiveness: no dithering

# Baked images kept for colours seen again, besides the ones windows show (about 6 MB each, in the temp folder,
# RAM on CoreELEC)
BAKE_KEEP = 4

# Pulled towards each corner in this order: (x, y) and its index in the PANEL_CORNERS order the colours
# arrive in (kodigui.BaseWindow.PANEL_CORNERS: topLeft, topRight, bottomLeft, bottomRight)
_CORNER_ORDER = ((1.0, 1.0, 3), (0.0, 1.0, 2), (1.0, 0.0, 1), (0.0, 0.0, 0))

_pruned = False
_mode = None

# bake(): its state, shared by every window's rest timer
_bakeLock = threading.Lock()
_baked = collections.OrderedDict()  # colours: image path, oldest first
# Keep texture bookkeeping and the small fade frames available while a full-size bake runs.
_textureLock = threading.Lock()
# Window to displayed image path (showing()).
_inUse = weakref.WeakKeyDictionary()  # type: weakref.WeakKeyDictionary[object, str]
_ditherImages = None  # the dither as Pillow's 'L' image, and black the same size
_bakeCount = 0
_bakeFolderReady = False
# named per run: Kodi may still hold an earlier run's image under the same name
_RUN = '{0:x}'.format(int(time.time() * 1000))
# Bakes go to RAM where the system has it (Linux's /dev/shm): Kodi's Python keeps its temp folder in Kodi's own, on
# CoreELEC the flash storage, which an image every few seconds would wear
_RAM_DIR = '/dev/shm'


def mode():
    """How the dither goes on, for this run: KODI, BAKE or CLASSIC (the module's docstring); NONE while the user has
    turned dithering off."""
    if util.getSetting('ui_no_dither', False):
        return NONE
    global _mode
    if _mode is None:
        if xbmc.getCondVisibility('System.SupportsTextureDither'):
            _mode = KODI
        elif _hasPillow():
            _mode = BAKE
        else:
            _mode = CLASSIC
        util.LOG('Colour panel: dither by {0}', _mode)
    return _mode


def _hasPillow():
    """Whether Pillow is there to import, without importing it here: that's the first bake's (on a timer thread)."""
    try:
        import importlib.util
        return importlib.util.find_spec('PIL') is not None
    except (ImportError, ValueError):
        return False


def _rgb(argb):
    """A corner's 'AARRGGBB' as 0-1 floats, or None for a corner without a colour."""
    if not argb or len(argb) != 8:
        return None
    try:
        return tuple(int(argb[i:i + 2], 16) / 255.0 for i in (2, 4, 6))
    except ValueError:
        return None


def grid(values, lift=True):
    """The panel's colours at the centre of each grid texel, as rows of bytes (R, G, B per texel). values: the 4
    corners' 'AARRGGBB' in PANEL_CORNERS order, '' for a corner without one - left out, as a corner with no colour
    is transparent in the 4-layer panel. lift: made brighter by the multiplying dither's mean, which darkens them
    again."""
    corners = [_rgb(v) for v in values]
    pulls = [(cx, cy, corners[i]) for cx, cy, i in _CORNER_ORDER if corners[i] is not None]
    lift = 1.0 / DITHER_MEAN if lift else 1.0
    rows = []
    for j in range(GRID_HEIGHT):
        # texel centres: Kodi's bilinear stretch puts texel i's value at (i + 0.5) / width of the screen
        y = (j + 0.5) / GRID_HEIGHT
        row = bytearray()
        for i in range(GRID_WIDTH):
            x = (i + 0.5) / GRID_WIDTH
            r = g = b = 0.0
            for cx, cy, colour in pulls:
                w = 1.0 - math.hypot(x - cx, y - cy) * REACH
                if w <= 0.0:
                    continue
                r += (colour[0] - r) * w
                g += (colour[1] - g) * w
                b += (colour[2] - b) * w
            row.extend(min(255, int(round(c * lift * 255))) for c in (r, g, b))
        rows.append(bytes(row))
    return rows


def png(rows, width=GRID_WIDTH, height=GRID_HEIGHT):
    """8-bit RGB PNG bytes from rows of R, G, B bytes - Kodi's Python has no image library."""
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data) & 0xFFFFFFFF)

    raw = b''.join(b'\x00' + row for row in rows)  # filter type 0 on every row
    return (b'\x89PNG\r\n\x1a\n' +
            chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(raw, 9)) +
            chunk(b'IEND', b''))


def folder():
    return os.path.join(util.PROFILE, 'panel')


def textureFor(values):
    """The texture file for the 4 corners' colours (PANEL_CORNERS order, 'AARRGGBB' or ''), written if it isn't there
    yet - or '' for no colours at all, which clears the panel to the window's own colour, as the 4-layer panel's
    transparent corners do. Lifted for the diffuse's darkening only where the template has it (CLASSIC); for BAKE it
    stands in, as the panel's mean colour, until the bake is ready."""
    if not any(values):
        return ''
    lift = mode() == CLASSIC
    # named for the dither's mean too, which the colours are lifted by: a new dither never reuses an old file
    path = os.path.join(folder(), '{0}.png'.format(
        hashlib.sha1('{0}|{1!r}|{2}'.format(VERSION, DITHER_MEAN if lift else 1.0,
                                            '|'.join(values)).encode('utf-8')).hexdigest()[:20]))
    try:
        if os.path.exists(path):
            # used again: kept the longest by the pruning, which goes by age
            os.utime(path, None)
            return path
        if not os.path.isdir(folder()):
            os.makedirs(folder())
        prune()
        # written aside and moved into place, so Kodi never reads half a file
        tmp = path + '.tmp'
        with open(tmp, 'wb') as fp:
            fp.write(png(grid(values, lift)))
        os.replace(tmp, path)
        return path
    except OSError as e:
        util.ERROR('Colour panel: no texture for {0}: {1}'.format(values, e), notify=False)
        return ''


def prune():
    """Once per run, before the run's first new file: the oldest files go once there are more than PRUNE_ABOVE.
    Not later - a window open now may repaint from a file it was given earlier (BaseWindow.repaintPanel())."""
    global _pruned
    if _pruned:
        return
    _pruned = True
    try:
        names = [n for n in os.listdir(folder()) if n.endswith('.png')]
        if len(names) <= PRUNE_ABOVE:
            return
        paths = sorted((os.path.join(folder(), n) for n in names), key=os.path.getmtime)
        for p in paths[:len(paths) - PRUNE_TO]:
            os.remove(p)
        util.DEBUG_LOG('Colour panel: pruned {0} old textures', len(paths) - PRUNE_TO)
    except OSError as e:
        util.LOG('Colour panel: pruning failed: {0}', e)


FADE_STEPS = 5


def _panelPixels(path):
    # png() writes an IHDR followed by one IDAT with unfiltered 32 x 18 RGB rows.
    with open(path, 'rb') as image:
        image.seek(33)
        length, kind = struct.unpack('>I4s', image.read(8))
        if kind != b'IDAT' or length > 4096:
            raise ValueError('Unexpected panel PNG')
        raw = zlib.decompress(image.read(length))
    stride = GRID_WIDTH * 3 + 1
    if len(raw) != GRID_HEIGHT * stride or any(raw[::stride]):
        raise ValueError('Unexpected panel pixels')
    return b''.join(raw[i + 1:i + stride] for i in range(0, len(raw), stride))


def _stepFolder():
    if os.path.isdir(_RAM_DIR) and os.access(_RAM_DIR, os.W_OK):
        directory = os.path.join(_RAM_DIR, 'pm4k-panel-steps')
    else:
        directory = os.path.join(folder(), 'steps')
    os.makedirs(directory, exist_ok=True)
    # Also bounds leftovers after an interrupted Kodi session. Keep recently submitted
    # filenames alive while Kodi consumes its GUI queue, plus any window's last frame.
    with _textureLock:
        cutoff = time.time() - 60
        paths = [entry for entry in os.scandir(directory) if entry.name.endswith('.png') or
                 (entry.name.endswith('.tmp') and entry.stat().st_mtime < cutoff)]
        if len(paths) > 16:
            shown = set(_inUse.values())
            for entry in sorted(paths, key=lambda e: e.stat().st_mtime)[:-8]:
                if entry.path not in shown:
                    os.remove(entry.path)
    return directory


def fadeFrames(source, target):
    """Four opaque intermediate grids, then the original destination texture."""
    try:
        first, last = _panelPixels(source), _panelPixels(target)
        directory = _stepFolder()
        for step in range(1, FADE_STEPS):
            data = bytes(((FADE_STEPS - step) * a + step * b + FADE_STEPS // 2) // FADE_STEPS
                         for a, b in zip(first, last))
            path = os.path.join(directory, hashlib.sha1(data).hexdigest() + '.png')
            with _textureLock:
                if not os.path.isfile(path):
                    stride = GRID_WIDTH * 3
                    rows = [data[i:i + stride] for i in range(0, len(data), stride)]
                    tmp = tempfile.NamedTemporaryFile(dir=directory, suffix='.tmp', delete=False)
                    try:
                        with tmp:
                            tmp.write(png(rows))
                        os.replace(tmp.name, path)
                    finally:
                        if os.path.exists(tmp.name):
                            os.unlink(tmp.name)
            yield path
    except (OSError, ValueError, zlib.error, struct.error) as error:
        util.DEBUG_LOG('Colour panel: stepping failed: {}', error)
    yield target


def bakeFolder():
    ram = os.path.isdir(_RAM_DIR) and os.access(_RAM_DIR, os.W_OK)
    return os.path.join(_RAM_DIR if ram else tempfile.gettempdir(), 'um4k-panel')


def bake(values):
    """The panel for these colours with the dither multiplied in, as one image the size of the dither - the diffuse's
    look as a single plain draw - or '' for no colours, or if it can't be made. Takes about 0.1 s (the first one of a
    run 0.3 s, for importing Pillow and loading the dither), so it runs on a window's rest timer, never the UI thread.
    The last BAKE_KEEP are kept for colours seen again; older ones go, except any a window still shows (showing()),
    which Kodi loads again from its file when the window comes back."""
    global _bakeCount
    if not any(values):
        return ''
    with _bakeLock:
        path = _baked.get(values)
        if path and os.path.exists(path):
            _baked[values] = _baked.pop(values)  # the newest now
            return path
        try:
            from PIL import Image
            dither, black = _dither(Image)
            small = Image.frombytes('RGB', (GRID_WIDTH, GRID_HEIGHT), b''.join(grid(values)))
            bilinear = getattr(Image, 'Resampling', Image).BILINEAR
            out = Image.composite(small.resize(dither.size, bilinear), black, dither)
            folder_ = _readyBakeFolder()
            _bakeCount += 1
            path = os.path.join(folder_, '{0}-{1}.bmp'.format(_RUN, _bakeCount))
            # BMP: written in a few ms, where even PNG's fastest level takes 0.3 s on these boxes. Written aside and
            # moved into place, so Kodi never reads half a file.
            out.save(path + '.tmp', 'BMP')
            os.replace(path + '.tmp', path)
        except Exception as e:  # Pillow's own errors are many; any of them just means no bake
            util.ERROR('Colour panel: no bake for {0}: {1}'.format(values, e), notify=False)
            return ''
        _baked[values] = path
        _forgetOldBakes()
        return path


def showing(window, path):
    """Which image a window shows now, so bake() never removes it."""
    with _textureLock:
        try:
            _inUse[window] = path
        except TypeError:  # not weakly referable: its image may go while it shows it
            pass


def _dither(Image):
    global _ditherImages
    if _ditherImages is None:
        path = os.path.join(util.translatePath(util.ADDON.getAddonInfo('path')), 'resources', 'skins', 'Main',
                            'media', 'script.plex', 'masks', 'panel-dither.png')
        dither = Image.open(path).convert('L')
        dither.load()
        _ditherImages = (dither, Image.new('RGB', dither.size, 0))
    return _ditherImages


def _readyBakeFolder():
    """The bake folder, cleared of earlier runs' images the first time."""
    global _bakeFolderReady
    path = bakeFolder()
    if not _bakeFolderReady:
        if os.path.isdir(path):
            for name in os.listdir(path):
                try:
                    os.remove(os.path.join(path, name))
                except OSError:
                    pass
        else:
            os.makedirs(path)
        _bakeFolderReady = True
    return path


def _forgetOldBakes():
    """All but the newest BAKE_KEEP go, among those no window shows. One a window shows stays listed, so it goes on a
    later bake, once no window shows it any more."""
    with _textureLock:
        shown = set(_inUse.values())
        spare = [values for values, path in _baked.items() if path not in shown]  # oldest first
        for values in spare[: max(0, len(spare) - BAKE_KEEP)]:
            try:
                os.remove(_baked.pop(values))
            except OSError:
                pass
