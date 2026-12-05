"""
The uno Home's cover (script-plex-home.xml.tpl's header) is a band that repeats the background, the colour panel and
the hero art over the hub rows that slid up out of view. Drawn on every frame, it added about a screen of fill
whenever the hero area redrew. It is only needed while rows slide: at rest, the rows above the focused one are hidden
(alpha 0, which Kodi skips), and so is the cover. HomeWindow.setHubFocus() marks the slide (rows.moving) for as long as
it runs.
"""

import copy
import tempfile
import threading
import xml.etree.ElementTree as ET
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import home  # noqa: E402

from .base import KodiTestCase, make_engine  # noqa: E402

FADE_OUT = ('fade', '100', '0')


def render(theme, name):
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import prepare_template_data

    engine = make_engine(tempfile.mkdtemp(prefix='um4k-cover-'))
    theme_dir = engine.theme_dir(theme)
    engine.prepare_loader([engine.custom_template_dir] + ([theme_dir] if theme_dir else []) + [engine.template_dir])
    data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
    return ET.fromstring(engine.compile('script-plex-{0}.xml.tpl'.format(name), data))


def fades(control):
    return {anim.get('condition'): anim for anim in control.findall('animation')
            if (anim.get('effect'), anim.get('start'), anim.get('end')) == FADE_OUT and anim.text == 'Conditional'}


class CoverTemplateTest(KodiTestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.root = render('uno', 'home')
        cls.parents = {child: parent for parent in cls.root.iter() for child in parent}

    def control(self, cid):
        return next(c for c in self.root.iter('control') if c.get('id') == cid)

    def test_compact_home_and_library_hubs_reclaim_the_summary_height(self):
        prop = 'String.IsEmpty(Window.Property(hide.hub.summary))'
        summary = self.control('9100').find("control[@type='textbox']")
        self.assertEqual(summary.findtext('visible'), prop)
        self.assertEqual(summary.findtext('label'), '$INFO[Window.Property(summary)]')
        height = int(summary.findtext('height'))
        cover = next(c for c in self.root.iter('control') if 'String.IsEmpty(Window.Property(rows.moving))' in fades(c))
        for control, delta in [(self.control('50'), -height), (cover, -height), (cover.find('control'), height)]:
            slide = control.find("animation[@condition='!{}']".format(prop))
            self.assertEqual((slide.get('end'), slide.get('time')), ('0,{}'.format(delta), '0'))
        for name in ('pre_play', 'episodes'):
            root = render('uno', name)
            self.assertNotIn('hide.hub.summary', ET.tostring(root, encoding='unicode'))
            self.assertTrue(any('Property(summary)' in c.findtext('label', '') for c in root.iter('control')))

    def test_home_without_library_tabs_moves_the_hero_rows_and_cover_together(self):
        cover = next(c for c in self.root.iter('control') if 'String.IsEmpty(Window.Property(rows.moving))' in fades(c))
        rows = self.control('50')
        self.assertEqual(cover.findtext('height'), rows.findtext('posy'))
        for control, delta in [(self.control('9100'), -80), (rows, -80), (cover, -80), (cover.find('control'), 80)]:
            slide = control.find("animation[@condition='!String.IsEmpty(Window.Property(hide.section_tabs))']")
            self.assertEqual((slide.get('end'), slide.get('time')), ('0,{}'.format(delta), '0'))

    def test_the_cover_draws_only_while_the_rows_slide(self):
        cover = self.control('2119')
        while cover.get('type') != 'grouplist':
            cover = self.parents[cover]
        self.assertIn('String.IsEmpty(Window.Property(rows.moving))', fades(cover))

    def test_rows_above_the_focus_hide_once_their_slide_is_over(self):
        slides = [effect for anim in self.control('50').findall('animation') for effect in anim.findall('effect')
                  if effect.get('type') == 'slide']
        self.assertTrue(slides)
        slide_ms = max(int(effect.get('time')) for effect in slides)
        rows = sorted((int(c.get('id')), c) for c in self.root.iter('control')
                      if c.get('type') == 'group' and 500 <= int(c.get('id') or 0) < 600)
        self.assertTrue(rows)
        for cid, row in rows:
            fade = fades(row).get('Integer.IsGreater(Window.Property(hub.focus),{0})'.format(cid - 500))
            self.assertIsNotNone(fade, cid)
            self.assertEqual((fade.get('time'), fade.get('reversible')), ('0', 'false'))
            self.assertGreaterEqual(int(fade.get('delay')), slide_ms)
            self.assertGreater(home.HomeWindow.ROWS_SLIDE_HOLD * 1000, int(fade.get('delay')))


class Timer(object):
    pending = []

    def __init__(self, delay, fn, args=()):
        self.delay, self.fn, self.args, self.daemon = delay, fn, args, False

    def start(self):
        Timer.pending.append(self)

    def cancel(self):
        Timer.pending.remove(self)


class SetHubFocusTest(KodiTestCase):
    def setUp(self):
        patcher = mock.patch.object(threading, 'Timer', Timer)
        patcher.start()
        self.addCleanup(patcher.stop)
        Timer.pending = []
        self.win = home.HomeWindow.__new__(home.HomeWindow)
        self.win.props = {}
        self.win.setProperty = lambda key, value: self.win.props.__setitem__(key, value)
        self.win.getProperty = lambda key: self.win.props.get(key, '')

    def settle(self):
        while Timer.pending:
            timer = Timer.pending.pop(0)
            timer.fn(*timer.args)

    def test_a_new_row_marks_the_slide_until_it_is_over(self):
        self.win.setHubFocus('2')
        self.assertEqual((self.win.props['hub.focus'], self.win.props['rows.moving']), ('2', '1'))
        self.assertEqual([timer.delay for timer in Timer.pending], [home.HomeWindow.ROWS_SLIDE_HOLD])
        self.settle()
        self.assertEqual(self.win.props['rows.moving'], '')

    def test_the_same_row_slides_nothing(self):
        self.win.setHubFocus('2')
        self.settle()
        self.win.setHubFocus('2')
        self.assertEqual((Timer.pending, self.win.props['rows.moving']), ([], ''))

    def test_entering_the_first_visible_row_from_the_rail_never_draws_the_cover(self):
        self.win.hasRail = True
        for first in (0, 3):
            self.win.props.clear()
            with mock.patch.object(home.xbmc, 'getCondVisibility',
                                   side_effect=lambda expr: expr == 'Control.IsVisible({})'.format(500 + first)):
                self.win.setHubFocus(str(first))
                self.assertEqual(self.win.props, {'hub.focus': str(first)})
                self.assertFalse(Timer.pending)
                self.win.setHubFocus(str(first + 1))
                self.assertEqual(self.win.props['rows.moving'], '1')
                self.settle()

    def test_a_second_move_keeps_the_cover_for_its_own_slide(self):
        self.win.setHubFocus('1')
        first = Timer.pending[0]
        self.win.setHubFocus('2')
        first.fn(*first.args)  # the first move's timer, already running when the second move cancelled it
        self.assertEqual(self.win.props['rows.moving'], '1')
        self.settle()
        self.assertEqual(self.win.props['rows.moving'], '')


class LegacyLayoutTest(KodiTestCase):
    def test_all_legacy_themes_keep_their_home_settings_and_stream_controls(self):
        for theme in ('classic', 'modern', 'modern-colored', 'modern-dotted'):
            with self.subTest(theme=theme):
                root = render(theme, 'home')
                self.assertIsNotNone(root.find(".//control[@type='fixedlist'][@id='101']"))
                self.assertNotIn('hide.hub.summary', ET.tostring(root, encoding='unicode'))
                self.assertIn('String.IsEmpty(Window.Property(busy)) + !String.IsEmpty(Window.Property(loading.content))',
                              [v.text for v in root.iter('visible')])
                self.assertIsNotNone(render(theme, 'settings').find(".//control[@type='list'][@id='100']"))
                for name, source in [('pre_play', 'Window.Property'), ('episodes', 'Container(400).ListItem.Property')]:
                    detail = render(theme, name)
                    self.assertIsNone(detail.find(".//control[@id='7800']"))
                    for prop in ('audio', 'subtitles'):
                        label = '$INFO[{}({})]'.format(source, prop)
                        self.assertTrue(any(c.findtext('label') == label for c in detail.iter('control')))
        gem = render('uno', 'home')
        loader = next(c for c in gem.iter('control')
                      if c.findtext('visible') == '!String.IsEmpty(Window.Property(loading.content))')
        self.assertEqual(len([s for s in loader.iter('label') if '34020' in s.text or '34021' in s.text]), 2)
