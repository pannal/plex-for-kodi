"""
Post-play in the Modern (2027) theme (themes/modern-2027/script-plex-video_player.xml.tpl): its related tiles' second line (the year,
and a film's runtime), no cast row (PM4K's own template has one, at 403), and the colour panel alone behind it, from
the item that just played - no hero art on this screen.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import kodigui, videoplayer  # noqa: E402

from .base import KodiTestCase  # noqa: E402

BULLET = u' \u2022 '


class Value(str):
    def asInt(self):
        return int(self or 0)


def related(kind, **values):
    data = dict(type=kind, year='1999', duration=Value('8160000'), isWatched=False, isFullyWatched=False,
                isPlayed=False, viewOffset=Value('0'))
    data.update(values)
    item = SimpleNamespace(**data)
    item.get = lambda key, default='': getattr(item, key, default)
    return item


class RelatedTilesTest(KodiTestCase):
    def tile(self, item):
        pager = videoplayer.RelatedPaginator.__new__(videoplayer.RelatedPaginator)
        mli = kodigui.ManagedListItem('x', data_source=item)
        with mock.patch.object(util, 'getProgressImage', return_value=''):
            pager.prepareListItem(item, mli)
        return mli.getProperty('subtitle')

    def test_a_films_year_and_runtime(self):
        runtime = util.durationToShortText(8160000, noSpaces=True)
        self.assertEqual(self.tile(related('movie')), '1999' + BULLET + runtime)

    def test_an_episodes_year(self):
        self.assertEqual(self.tile(related('episode')), '1999')


class CastRowTest(KodiTestCase):
    def window(self):
        win = videoplayer.VideoPlayerWindow.__new__(videoplayer.VideoPlayerWindow)
        win.next = None
        thumb = mock.Mock(asTranscodedImageURL=lambda *a: '/r')
        win.prev = SimpleNamespace(roles=lambda: [SimpleNamespace(tag='A', role='B', thumb=thumb)])
        return win

    def test_none_without_the_row(self):
        win = self.window()
        win.rolesListControl = None
        self.assertFalse(win.fillRoles())

    def test_the_row_when_the_template_has_it(self):
        win = self.window()
        win.rolesListControl = mock.Mock()
        self.assertTrue(win.fillRoles())
        self.assertEqual(len(win.rolesListControl.addItems.call_args[0][0]), 1)


class PanelTest(KodiTestCase):
    def test_the_panel_from_what_just_played(self):
        win = videoplayer.VideoPlayerWindow.__new__(videoplayer.VideoPlayerWindow)
        win.prev = SimpleNamespace(ratingKey='5')
        win.updatePanelFrom = mock.Mock()
        win.setPostPlayBackground()
        win.updatePanelFrom.assert_called_once_with(win.prev)
