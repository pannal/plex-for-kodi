"""
The Modern (2027) theme's media details popup (info.MediaDetailsDialog, themes/modern-2027/script-plex-media_details_dialog.xml.tpl):
Info on pre-play and the episodes screen shows a video's files, streams and chapters in a popup, the screen behind
already showing the rest; PM4K's own theme opens the full-screen InfoWindow, its breakdown under the summary.
"""

from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402
from lib import menu_colors, seamless_branching  # noqa: E402
from lib.windows import episodes, info, kodigui, preplay  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface, fixture, make_engine  # noqa: E402


def movie():
    ensure_plex_interface()
    return video.Movie(ET.fromstring(fixture('plexnet', 'movie.xml')).find('Video'), server=mock.Mock())


class DetailsTest(KodiTestCase):
    def setUp(self):
        super(DetailsTest, self).setUp()
        for name, value in (('get_imdb_id', None), ('is_seamless_branching_movie', False)):
            patcher = mock.patch.object(seamless_branching.sbm, name, return_value=value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_the_breakdown(self):
        text = info.formatMediaDetails(movie())
        self.assertTrue(text.startswith('Media\nFile: '))
        self.assertIn('\nVideo: 3840x2160', text)
        name = text.split('File: ', 1)[1].split('\nAdded:', 1)[0]
        self.assertTrue(all(len(line) <= 44 for line in name.split('\n')))
        self.assertEqual(info.formatMediaDetails(mock.Mock()), '')

    def test_info_windows_summary_and_breakdown(self):
        win = info.InfoWindow.__new__(info.InfoWindow)
        win.video, win.info = movie(), 'Summary.'
        self.assertTrue(win.getVideoInfo().startswith('Summary.\n\n\n\nMedia\nFile: '))
        win.video = mock.Mock()
        self.assertEqual(win.getVideoInfo(), 'Summary.')

    def test_the_popup(self):
        dlg = info.MediaDetailsDialog.__new__(info.MediaDetailsDialog)
        dlg.video, dlg.hideChapterNames = movie(), False
        dlg.props = {}
        dlg.setProperty = lambda key, value: dlg.props.__setitem__(key, value)
        dlg.setFocusId = mock.Mock()
        with mock.patch.object(
            info.menu_colors, 'apply_palette', wraps=menu_colors.apply_palette
        ) as applied:
            dlg.onFirstInit()
        applied.assert_called_once_with(dlg, neutral=False)
        for key in menu_colors.KEYS:
            self.assertIn(key, dlg.props)
        self.assertEqual(dlg.props.get('initialized'), '1')
        self.assertTrue(dlg.props['info'].startswith('Media'))
        dlg.setFocusId.assert_called_once_with(101)

    def test_right_slide_out_drawer_template(self):
        import os

        for crossfade in (True, False):
            target = self.mktemp()
            engine = make_engine(target)
            engine.context.setdefault('core', {})['panel_crossfade'] = crossfade
            engine.apply('modern-2027', lambda *args: None)
            root = ET.parse(
                os.path.join(target, 'script-plex-media_details_dialog.xml')
            ).getroot()
            controls = root.find('controls')
            drawer = controls.find("control[@type='group']")
            self.assertIsNotNone(drawer)
            self.assertEqual(drawer.get('id'), '200')
            self.assertEqual(
                drawer.findtext('visible'),
                '!String.IsEmpty(Window.Property(initialized))',
            )
            self.assertEqual(drawer.findtext('posx'), '1280')
            self.assertEqual(drawer.findtext('posy'), '0')
            self.assertEqual(drawer.findtext('width'), '640')
            self.assertEqual(drawer.findtext('height'), '1080')
            slides = [
                a for a in drawer.findall('animation') if a.get('effect') == 'slide'
            ]
            if crossfade:
                self.assertEqual(
                    [(a.text.strip(), a.get('start'), a.get('end')) for a in slides],
                    [('Visible', '640,0', '0,0'), ('WindowClose', '0,0', '640,0')],
                )
            else:
                self.assertEqual(slides, [])
            border_imgs = [
                img
                for img in drawer.findall("control[@type='image']")
                if img.findtext('colordiffuse') == '$INFO[Window(10000).Property(script.plex.menu.border)]'
            ]
            self.assertEqual(len(border_imgs), 1)
            self.assertEqual(border_imgs[0].findtext('posx'), '0')
            self.assertEqual(border_imgs[0].findtext('width'), '1')
            diffuses = [el.text for el in drawer.iter('colordiffuse')]
            self.assertIn('$INFO[Window(10000).Property(script.plex.menu.surface)]', diffuses)
            self.assertIn('$INFO[Window(10000).Property(script.plex.menu.border)]', diffuses)


class InfoButtonTest(KodiTestCase):
    def test_pre_play(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = mock.Mock()
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(info, 'showMediaDetails') as shown:
            win.infoButtonClicked()
        shown.assert_called_once_with(win.video)

    def test_pm4ks_info_window(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = mock.Mock(type='movie')
        win.getProperty = lambda key: ''
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False), \
                mock.patch.object(info, 'showMediaDetails') as shown, \
                mock.patch.object(preplay.opener, 'handleOpen') as opened:
            win.infoButtonClicked()
        shown.assert_not_called()
        self.assertIs(opened.call_args[0][0], info.InfoWindow)

    def test_an_episode(self):
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        episode = mock.Mock()
        mli = kodigui.ManagedListItem('Pilot', data_source=episode)
        win.episodeListControl = mock.Mock(getSelectedItem=lambda: mli)
        win.noTitles = True
        win.hideSpoilers = lambda ep, **kw: True
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True), \
                mock.patch.object(info, 'showMediaDetails') as shown:
            win.infoButtonClicked()
        shown.assert_called_once_with(episode, hide_chapter_names=True)
