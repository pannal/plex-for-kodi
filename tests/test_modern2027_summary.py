"""
The Modern (2027) theme's summaries: the hero's summary box shows the summary cut to fit, and the button over it (350) opens the
whole of it in a popup (info.SummaryDialog, themes/modern-2027/script-plex-artist_info_dialog.xml.tpl) - on the album,
playlist, show and artist screens. The movie screen shows the scrolling summary directly. PM4K's own templates have no such button and show the whole summary.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import menu_colors, util  # noqa: E402
from lib.windows import info, playlist, preplay, subitems, tracks  # noqa: E402

from .base import KodiTestCase, Modern2027TestCase, make_engine  # noqa: E402

LONG = ' '.join(['word'] * 200)


class ParagraphsTest(KodiTestCase):
    def test_every_paragraph_break_a_blank_line(self):
        self.assertEqual(util.widenParagraphBreaks('One.\r\nTwo.\r\n\r\nThree.\n \nFour.'),
                         'One.\n\nTwo.\n\nThree.\n\nFour.')
        self.assertEqual(util.widenParagraphBreaks('Them -- and us --- not ---- this'),
                         u'Them \u2013 and us --- not ---- this')
        self.assertEqual(util.widenParagraphBreaks(''), '')


def screen(cls, button=True):
    win = cls.__new__(cls)
    win.props = {}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.getControl = mock.Mock() if button else mock.Mock(side_effect=RuntimeError('Non-Existent Control 350'))
    win.setupSummary()
    return win


class SummaryBoxTest(Modern2027TestCase, KodiTestCase):
    def test_cut_to_its_box_with_the_button(self):
        win = screen(subitems.ShowWindow)
        win.setSummary(LONG)
        self.assertEqual(win.props['summary'], util.summaryForBox(LONG))
        self.assertLess(len(win.props['summary']), len(LONG))

    def test_whole_without_it(self):
        win = screen(subitems.ShowWindow, button=False)
        win.setSummary(LONG)
        self.assertEqual(win.props['summary'], LONG)

    def test_the_button_opens_the_whole_summary(self):
        cases = (
            (tracks.AlbumWindow, 'album', SimpleNamespace(title='Record')),
            (playlist.PlaylistWindow, 'playlist', SimpleNamespace(title='Mix')),
            (subitems.ShowWindow, 'mediaItem', SimpleNamespace(title='Show')),
            (subitems.ArtistWindow, 'mediaItem', SimpleNamespace(title='Band')),
            (preplay.PrePlayWindow, 'video', SimpleNamespace(title='Film')),
        )
        for cls, attr, item in cases:
            win = screen(cls)
            setattr(win, attr, item)
            win.sidebarClicked = lambda cid: False
            win.setSummary(LONG)
            with mock.patch.object(info, 'showSummary') as shown:
                win.onClick(350)
            shown.assert_called_once_with(item.title, LONG)


class SummaryDialogTest(KodiTestCase):
    def test_its_title_and_text(self):
        dialog = info.SummaryDialog.__new__(info.SummaryDialog)
        dialog.props = {}
        dialog.setProperty = lambda key, value: dialog.props.__setitem__(key, value)
        dialog.setFocusId = mock.Mock()
        dialog.title, dialog.subtitle, dialog.info = 'Show', None, 'One.\nTwo.'
        with mock.patch.object(info.kodigui, 'waitForVisibility'), mock.patch.object(
            info.menu_colors, 'apply_palette', wraps=menu_colors.apply_palette
        ) as applied:
            dialog.onFirstInit()
        applied.assert_called_once_with(dialog, neutral=False)
        for key in menu_colors.KEYS:
            self.assertIn(key, dialog.props)
        self.assertEqual(dialog.props.get('initialized'), '1')
        self.assertEqual(dialog.props['title'], 'Show')
        self.assertEqual(dialog.props['subtitle'], '')
        self.assertEqual(dialog.props['info'], 'One.\n\nTwo.')
        dialog.setFocusId.assert_called_once_with(102)

    def test_right_slide_out_drawer_template(self):
        import os
        import xml.etree.ElementTree as ET

        target = self.mktemp()
        engine = make_engine(target)
        engine.apply('modern-2027', lambda *args: None)
        root = ET.parse(
            os.path.join(target, 'script-plex-artist_info_dialog.xml')
        ).getroot()
        drawer = root.find("controls/control[@type='group']")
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
        slides = [a for a in drawer.findall('animation') if a.get('effect') == 'slide']
        self.assertEqual(
            [(a.text.strip(), a.get('start'), a.get('end')) for a in slides],
            [('Visible', '640,0', '0,0'), ('WindowClose', '0,0', '640,0')],
        )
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
