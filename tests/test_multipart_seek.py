# coding=utf-8
"""A seek inside the playing part of a multi-part Plex file goes to Kodi as a position in that part's own file."""

from __future__ import absolute_import

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import player  # noqa: E402
from plexnet import plexplayer, util  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def handler_on_part(start_seconds, duration_ms):
    """A direct-play handler on one part, its metadata as PlexPlayer._build() links a Plex file's parts."""
    playing = plexplayer.PlexPlayer.__new__(plexplayer.PlexPlayer)
    playing.metadata = util.AttributeDict(startOffset=start_seconds, partDuration=duration_ms)
    handler = player.SeekPlayerHandler.__new__(player.SeekPlayerHandler)
    handler.mode = handler.MODE_ABSOLUTE
    handler.player = SimpleNamespace(
        playerObject=playing, isExternal=False, playState='playing', STATE_PAUSED='paused', _playVideo=mock.Mock()
    )
    return handler


class MultipartSeekTest(KodiTestCase):
    def seeks(self, handler, offset):
        with mock.patch.object(handler, 'seekAbsolute', return_value=True) as seek_absolute:
            handler.seek(offset)
        return [call.args[0] for call in seek_absolute.call_args_list]

    def test_seek_in_the_playing_part_uses_its_own_position(self):
        self.assertEqual(self.seeks(handler_on_part(0, 1_800_000), 600_000), [600_000])
        self.assertEqual(self.seeks(handler_on_part(1800, 1_900_000), 1_860_000), [60_000])

    def test_seek_outside_the_playing_part_restarts_at_the_whole_file_offset(self):
        handler = handler_on_part(1800, 1_900_000)

        self.assertEqual(self.seeks(handler, 600_000), [])

        handler.player._playVideo.assert_called_once_with(600_000, seeking=handler.SEEK_IN_PROGRESS, force_update=False)
