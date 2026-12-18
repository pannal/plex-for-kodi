"""
Back on the album screen, the track that played is selected again. A multi-disc album's disc headers are rows with no
track behind them (fillTracks()), so the search for the track skips them.
"""

from types import SimpleNamespace

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import tracks  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Rows(list):
    selected = None

    def setSelectedItem(self, mli):
        self.selected = mli


class AlbumReturnTest(KodiTestCase):
    def test_the_played_track_is_selected_past_a_disc_header(self):
        played = SimpleNamespace(dataSource=SimpleNamespace(ratingKey='42'))
        rows = Rows([SimpleNamespace(dataSource=None), SimpleNamespace(dataSource=SimpleNamespace(ratingKey='41')),
                     SimpleNamespace(dataSource=None), played])
        host = SimpleNamespace(trackListControl=rows)
        tracks.AlbumWindow.selectTrack(host, '42')
        self.assertIs(rows.selected, played)
