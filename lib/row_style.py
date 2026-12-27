"""
Row style: how Home draws Jellyfin's and Silo's rows (the row_style setting).

The server's own look, the default, gives each row the shape the server's own app gives it. The server code names that
shape in the row's cardShape attribute (jellynet, silonet): Continue Watching and Next Up are wide there, for one.
Plex's look draws them the way Home draws a Plex server's rows: posters (episodes too, as on Plex's TV rows), square
tiles for music and photos, and wide tiles only for clips and videos. Plex's rows name no shape, so neither look
changes them.
"""

from . import util

SETTING = 'row_style'
PLEX = 'plex'
SERVER = 'server'

SQUARE_KINDS = ('album', 'artist', 'photo', 'track')
WIDE_KINDS = ('clip', 'video')


def shapeFor(hub):
    """The tile shape ('poster', 'ar16x9' or 'square') of a Jellyfin or Silo row by the setting; None for a Plex row."""
    own = getattr(hub, 'cardShape', None)
    if not own:
        return None
    if util.getSetting(SETTING, SERVER) != PLEX:
        return str(own)
    kind = getattr(hub, 'type', None)
    if kind == 'mixed' and hub.items:
        kind = hub.items[0].type
    if kind in SQUARE_KINDS:
        return 'square'
    if kind in WIDE_KINDS:
        return 'ar16x9'
    return 'poster'
