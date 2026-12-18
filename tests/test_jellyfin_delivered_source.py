"""
An automatic pick whose source PlaybackInfo doesn't offer plays the source Jellyfin returns instead: the player and
the local history take that source's file and runtime, not the intended one's.
"""

from types import SimpleNamespace
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from jellynet import detail  # noqa: E402
from plexnet import plexplayer, video  # noqa: E402

from . import jellynet_items as items  # noqa: E402
from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class DeliveredSourceTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    RUNTIMES = {'a': 6000000, 'b': 7200000}

    def build(self, delivered):
        """delivered: 'picked', 'other' (the item's other source) or a source ID the item doesn't list."""
        node = ET.Element('Video', type='movie', ratingKey='m1', key='/library/metadata/m1', title='Example')
        for source_id, seconds in (('a', 6000), ('b', 7200)):
            streams = [items.video_stream(0), items.audio_stream(1)]
            node.append(detail.mediaElement('m1', items.media_source(source_id, streams, seconds=seconds)))
        server = mock.Mock(platform='jellyfin')
        server.startPlayback.return_value = SimpleNamespace(
            media_source_id=delivered,
            is_transcoded=True,
            is_direct_play=False,
            url='http://jellyfin/stream',
            start_seconds=0,
        )
        server.watchInfo.return_value = ([], None)
        server.hasPreviews.return_value = False
        movie = video.Movie(node, server=server)
        player = plexplayer.PlexPlayer(movie)
        picked = player.choice.part.id  # the automatic pick
        other = 'a' if picked == 'b' else 'b'
        wanted = {'picked': picked, 'other': other}.get(delivered, delivered)
        server.startPlayback.return_value.media_source_id = wanted
        return player._buildJellyfin(server), movie, wanted

    def test_the_source_jellyfin_delivers_is_the_one_played_and_recorded(self):
        # jellyfin-M07, jellyfin-m05
        metadata, movie, delivered = self.build('other')
        self.assertEqual(movie.mediaChoice.media.id, delivered)
        self.assertEqual(metadata.duration, self.RUNTIMES[delivered])

    def test_the_intended_source_stays_when_jellyfin_delivers_it(self):
        metadata, movie, delivered = self.build('picked')
        self.assertEqual(movie.mediaChoice.media.id, delivered)
        self.assertEqual(metadata.duration, self.RUNTIMES[delivered])

    def test_a_source_the_item_does_not_list_is_refused(self):
        with self.assertRaises(plexplayer.DecisionFailure):
            self.build('c')
