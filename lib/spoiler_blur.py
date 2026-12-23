# coding=utf-8
"""
Client-side Gaussian blur cache for unwatched episode thumbnails on servers that do not support
server-side image blurring (e.g., Silo, where SiloServer.blursImages is False).

Callers immediately display spoiler-safe show artwork so the raw episode still is never exposed,
then swap in the cached blurred JPEG once Pillow finishes (or synchronously on cache hits).
Platforms without Pillow stay safely on the show artwork fallback.
"""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import os
import tempfile
import threading
from urllib.parse import parse_qsl, quote, urlencode, urlsplit, urlunsplit

from kodi_six import xbmc, xbmcvfs
import requests

from lib import util


CACHE_DIR = os.path.join(util.PROFILE, 'cache', 'spoiler_blur')
_MAX_BYTES = 8 * 1024 * 1024
_MAX_CACHE_FILES = 200
_VOLATILE_QUERY_KEYS = frozenset(('exp', 'sig', 'expires', 'signature', 'token', 'x-plex-token'))

_lock = threading.Lock()
_in_flight = {}  # key -> [callbacks]
_executor = None


def available():
    """Whether Pillow (PIL.Image + PIL.ImageFilter) is importable in this Kodi Python runtime."""
    try:
        import PIL.Image  # noqa: F401
        import PIL.ImageFilter  # noqa: F401
    except ImportError:
        return False
    return True


def native_blur_available():
    """Whether Kodi natively supports image://.../transform?blur=<radius> (e.g. p3i Kodi 21)."""
    try:
        return bool(xbmc.getCondVisibility('System.SupportsImageBlur'))
    except (AttributeError, RuntimeError, TypeError, ValueError):
        return False


def native_blur_url(url, width, height, blur):
    """Build a Kodi image:// transform URL that blurs url natively in Kodi's texture cache."""
    raw = str(url or '')
    if not raw or not blur or raw.startswith('image://'):
        return ''
    opts = []
    w = int(width or 0)
    h = int(height or 0)
    b = max(1, int(blur))
    if w > 0:
        opts.append(f'width={w}')
    if h > 0:
        opts.append(f'height={h}')
    opts.append(f'blur={b}')
    return f"image://{quote(raw, safe='')}/transform?{'&'.join(opts)}"


def _webp_supported():
    """Whether this runtime's Pillow build can decode WebP images."""
    try:
        from PIL import features

        return bool(features.check('webp'))
    except (ImportError, AttributeError, ValueError, RuntimeError):
        try:
            from PIL import WebPImagePlugin

            return bool(getattr(WebPImagePlugin, 'SUPPORTED', False))
        except (ImportError, AttributeError):
            return False


def _is_webp_url(url):
    return urlsplit(str(url or '')).path.lower().endswith('.webp')


def _read_kodi_image_bytes(url):
    """Decode an image URL through Kodi's image:// VFS into JPEG/PNG bytes for Pillow builds without libwebp."""
    raw = str(url or '')
    if not raw or raw.startswith('image://'):
        return None
    handle = xbmcvfs.File(f"image://{quote(raw, safe='')}/")
    try:
        size = handle.size()
        if size is not None and size > _MAX_BYTES:
            return None
        data = handle.readBytes()
        if not data or len(data) > _MAX_BYTES:
            return None
        return bytes(data)
    finally:
        handle.close()


def _normalize_url(url):
    """Strip rotating auth/signature query params so signed artwork URLs hit the disk cache across rotations."""
    parts = urlsplit(str(url or ''))
    if not parts.query:
        return str(url or '')
    kept = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() not in _VOLATILE_QUERY_KEYS]
    kept.sort()
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(kept), ''))


def _cache_key(url, width, height, blur):
    raw = '{}|{}x{}|{}'.format(_normalize_url(url), int(width or 0), int(height or 0), int(blur or 0))
    return hashlib.sha1(raw.encode('utf-8')).hexdigest()


def _path_for_key(key):
    return os.path.join(CACHE_DIR, key + '.jpg')


def cached_path(url, width, height, blur):
    """Return the local path to an already-blurred JPEG if cached on disk, else None."""
    if not url or not blur:
        return None
    path = _path_for_key(_cache_key(url, width, height, blur))
    return path if os.path.isfile(path) else None


def _submit(fn):
    global _executor
    with _lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix='spoiler-blur')
        executor = _executor
    return executor.submit(fn)


def _prune_cache(cache_dir):
    try:
        entries = []
        for name in os.listdir(cache_dir):
            if name.endswith('.jpg'):
                full = os.path.join(cache_dir, name)
                try:
                    entries.append((os.path.getmtime(full), full))
                except OSError:
                    pass
        if len(entries) <= _MAX_CACHE_FILES:
            return
        entries.sort()
        for _, victim in entries[: len(entries) - _MAX_CACHE_FILES]:
            try:
                os.unlink(victim)
            except OSError:
                pass
    except OSError:
        pass


def _download_bytes(url, server=None):
    session = getattr(getattr(server, 'client', None), 'session', None)
    if session is not None and hasattr(session, 'request'):
        resp = session.request('GET', url, timeout=(3, 6), stream=True)
    else:
        resp = requests.get(url, timeout=(3, 6), stream=True)
    try:
        resp.raise_for_status()
        buf = bytearray()
        if hasattr(resp, 'iter_content'):
            for chunk in resp.iter_content(16384):
                if not chunk:
                    continue
                buf.extend(chunk)
                if len(buf) > _MAX_BYTES:
                    return None
            return bytes(buf)
        data = resp.content
        return data if data and len(data) <= _MAX_BYTES else None
    finally:
        if hasattr(resp, 'close'):
            resp.close()


def _blur_to_file(url, width, height, blur, target_path, server=None):
    from PIL import Image, ImageFilter

    used_kodi_vfs = _is_webp_url(url) and not _webp_supported()
    data = _read_kodi_image_bytes(url) if used_kodi_vfs else _download_bytes(url, server=server)
    if not data:
        return None

    try:
        img = Image.open(io.BytesIO(data))
    except OSError:
        if used_kodi_vfs:
            raise
        fallback_data = _read_kodi_image_bytes(url)
        if not fallback_data:
            raise
        img = Image.open(io.BytesIO(fallback_data))

    with img:
        w = max(1, int(width or img.width))
        h = max(1, int(height or img.height))
        img = img.convert('RGB')
        img.thumbnail((w, h))
        blurred = img.filter(ImageFilter.GaussianBlur(radius=float(blur)))
        cache_dir = os.path.dirname(target_path)
        os.makedirs(cache_dir, exist_ok=True)
        fd, tmp_path = tempfile.mkstemp(prefix='.blur-', suffix='.jpg', dir=cache_dir)
        try:
            with os.fdopen(fd, 'wb') as out:
                blurred.save(out, format='JPEG', quality=82)
            os.replace(tmp_path, target_path)
        except Exception:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
    _prune_cache(os.path.dirname(target_path))
    return target_path


def blur_async(url, width, height, blur, on_ready, server=None):
    """Fetch, blur, cache, and deliver a local JPEG path to on_ready(path) on a worker thread.

    Returns True if a cached result or background job was scheduled, False when Pillow is unavailable.
    """
    if not url or not blur or on_ready is None or not available():
        return False

    key = _cache_key(url, width, height, blur)
    target = _path_for_key(key)
    if os.path.isfile(target):
        on_ready(target)
        return True

    with _lock:
        waiters = _in_flight.get(key)
        if waiters is not None:
            waiters.append(on_ready)
            return True
        _in_flight[key] = [on_ready]

    def work():
        result = None
        try:
            result = _blur_to_file(url, width, height, blur, target, server=server)
        except Exception as exc:
            util.DEBUG_LOG('spoiler_blur: failed to blur {}: {}', _normalize_url(url), exc)
        with _lock:
            callbacks = _in_flight.pop(key, ())
        if result:
            for cb in callbacks:
                try:
                    cb(result)
                except Exception:
                    util.ERROR()

    _submit(work)
    return True
