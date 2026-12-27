"""Static geometry of the Home and Recommended scrolling viewport."""

import copy
import tempfile
import xml.etree.ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True

from .base import KodiTestCase, make_engine  # noqa: E402


def render(theme, name):
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import prepare_template_data

    engine = make_engine(tempfile.mkdtemp(prefix='um4k-cover-'))
    engine.prepare_loader([engine.custom_template_dir] + engine.theme_dirs(theme) + [engine.template_dir])
    data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
    return ET.fromstring(engine.compile('script-plex-{0}.xml.tpl'.format(name), data))


class HubViewportTest(KodiTestCase):
    def test_reserved_tiles_render_cards_in_all_home_tile_shapes(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            row = render(theme, 'home').find(".//control[@id='400']")
            layouts = row.findall('itemlayout') + row.findall('focusedlayout')
            self.assertEqual(len(layouts), 6)
            for layout in layouts:
                with self.subTest(theme=theme, layout=layout.tag, condition=layout.get('condition')):
                    cards = layout.findall('control/control')
                    self.assertEqual(len(cards), 1)
                    self.assertEqual(cards[0].findtext('visible'), 'String.IsEmpty(ListItem.Property(is.end)) | '
                                     '!String.IsEmpty(ListItem.Property(is.placeholder))')

    def test_detail_headers_sample_art_and_child_windows_clear_the_previous_frame(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            for window in ('pre_play', 'pre_play-wl', 'seasons', 'episodes', 'posters'):
                with self.subTest(theme=theme, window=window):
                    root = render(theme, window)
                    self.assertEqual(root.findtext('backgroundcolor'), '0xff111111')
                    if window != 'posters':
                        self.assertIsNotNone(root.find(".//control[@id='9221']"))
                        self.assertTrue(any('header.tint.texture' in (c.text or '') for c in root.iter('texture')))
        self.assertIsNone(render('modern', 'pre_play').find(".//control[@id='9221']"))

    def test_codec_glyphs_fit_and_are_centered_in_each_pill(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            for window in ('pre_play', 'episodes'):
                with self.subTest(theme=theme, window=window):
                    root = render(theme, window)
                    for suffix, size in (('home/type/show.png', 22), ('media_info_pills/audio.png', 26),
                                         ('media_info_pills/subtitle.png', 26)):
                        icons = [c for c in root.iter('control') if c.findtext('texture') == 'script.plex/' + suffix
                                 and c.findtext('width') == str(size)]
                        self.assertEqual(len(icons), 9)
                        for icon in icons:
                            self.assertEqual(float(icon.findtext('posy')) * 2 + float(icon.findtext('height')), 36)
                            self.assertEqual(icon.findtext('aspectratio'), 'keep')

    def test_bold_clock_uses_outline_only_for_unknown_solid_background(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            clocks = [c for c in render(theme, 'home').iter('control') if c.findtext('label') == '$INFO[System.Time]']
            self.assertTrue(all(c.findtext('font') == 'font25_title' for c in clocks))
            edges = [c for c in clocks if (c.findtext('right'), c.findtext('posy')) != ('175', '30')]
            fallback = edges
            self.assertEqual(len(fallback), 4)
            self.assertTrue(all(c.findtext('textcolor') == 'FF000000' for c in fallback))
            for c in fallback:
                self.assertIn('!String.IsEmpty(Window.Property(use_solid_background))', c.findtext('visible'))
                self.assertIn('String.IsEmpty(Window.Property(clock.solid_ink))', c.findtext('visible'))
            plain = [c for c in clocks if c not in edges]
            self.assertEqual([c.findtext('textcolor') for c in plain], ['FF000000', 'FFFFFFFF'])
            self.assertTrue(all('String.IsEqual(Window.Property(clock.ink),black)' in c.findtext('visible') for c in plain))

    def test_tabs_share_a_content_aligned_underline_across_screens(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            for window, tab_id in [('home', '320'), ('posters', '320'), ('seasons', '205'), ('episodes', '205')]:
                with self.subTest(theme=theme, window=window):
                    root = render(theme, window)
                    tabs = root.find(".//control[@id='{}']".format(tab_id))
                    self.assertEqual(tabs.findtext('orientation'), 'horizontal')
                    if tab_id == '205':
                        self.assertEqual(tabs.findtext('scrolltime'), '1')
                        strip = next(c for c in root.iter('control') if c.get('type') == 'grouplist' and c.findtext('visible') == 'Control.IsVisible(205)')
                        children = strip.findall('control')
                        self.assertEqual(strip.findtext('posx'), '113')
                        self.assertEqual(strip.findtext('itemgap'), '28')
                        for arrow, prop in ((children[0], 'tab.before'), (children[-1], 'tab.after')):
                            self.assertIn(prop, arrow.findtext('visible'))
                            self.assertEqual(arrow.findtext('width'), '14')
                        for slot, cell in enumerate(children[1:-1]):
                            target = cell.find("control[@type='button']")
                            label = cell.find(".//control[@type='label']")
                            self.assertEqual(target.findtext('label'), label.findtext('label'))
                            self.assertIn('tab.label.{}'.format(slot), label.findtext('label'))
                    for direction in ('onleft', 'onright'):
                        self.assertEqual([a.text for a in tabs.findall(direction)], [tab_id])
                    self.assertEqual(int(tabs.findtext('width')) // 100, 4 if tab_id == '320' else 7)
                    buttons = [c for c in root.iter('control') if c.get('id', '').isdigit()
                               and 7400 <= int(c.get('id')) < 7407]
                    self.assertEqual(len(buttons), 4 if tab_id == '320' else 7)
                    for i, button in enumerate(buttons):
                        self.assertEqual(button.findtext('width'), 'auto')
                        target = '$INFO[Container(205).ListItem.Property(tab.index.{})],absolute'.format(i) if tab_id == '205' else str(i)
                        self.assertEqual(button.findtext('onclick'), 'SetFocus({},{})'.format(tab_id, target))
                        slot = next(c for c in root.iter('control') if button in list(c))
                        layers = slot.find("control[@type='group']").findall('control')
                        self.assertEqual(len(layers), 4)
                        self.assertFalse(any(c.find('visible') is not None for c in layers))
                        self.assertIsNone(layers[0].find('animation'))
                        self.assertTrue(layers[1].findtext('control/texturenofocus').endswith('tab-selected.png'))
                        self.assertTrue(layers[2].findtext('control/texturenofocus').endswith('tab-hover.png'))
                        self.assertEqual(layers[3].find('control/texturenofocus').get('colordiffuse'), 'FFFFCD60')

    def test_episode_title_summary_and_art_spacing(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            root = render(theme, 'episodes')
            labels = {c.findtext('label'): c for c in root.iter('control')}
            title = labels['$INFO[Container(400).ListItem.Property(title)]']
            self.assertEqual((title.findtext('width'), title.findtext('scroll')), ('1120', 'true'))
            show = labels['$INFO[Container(400).ListItem.Property(show.title)]']
            logo = next(c for c in root.iter('control') if c.findtext('texture') == '$INFO[Window.Property(clear.logo)]')
            self.assertEqual((show.findtext('posy'), logo.findtext('posy')), ('28', '-20'))
            self.assertEqual(logo.find('aspectratio').get('aligny'), 'bottom')
            self.assertEqual(title.findtext('posy'), '97')
            summary = labels['$INFO[Container(400).ListItem.Property(summary)]']
            self.assertIsNotNone(root.find(".//control[@id='7850']"))
            self.assertIsNotNone(summary.find("animation[@condition='!Control.IsVisible(7850)']"))
            row = next(c for c in root.iter('control') if c.find("control[@id='500']") is not None)
            self.assertEqual(row.findtext('posy'), '447')

    def test_detail_action_pills_align_with_the_content_column(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            for window in ('episodes', 'seasons', 'pre_play', 'pre_play-wl'):
                root = render(theme, window)
                row = root.find(".//control[@id='300']")
                origin = int(root.find(".//control[@id='50']/posx").text)
                self.assertEqual(origin + int(row.findtext('posx')) + 8, 113)
                if window == 'seasons':
                    self.assertIsNone(root.find(".//control[@id='350']"))
                    self.assertFalse(any(n.text == '350' for c in root.iter('control') for n in c if n.tag.startswith('on')))
                    self.assertTrue(any(c.findtext('label') == '$INFO[Window.Property(summary)]' for c in root.iter('control')))

    def test_movie_hero_spacing_applies_only_with_a_clear_logo(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            for window in ('pre_play', 'pre_play-wl'):
                root = render(theme, window)
                logo = next(c for c in root.iter('control') if c.findtext('texture') == '$INFO[Window.Property(clear.logo)]')
                title = next(c for c in root.iter('control') if c.findtext('visible') == 'String.IsEmpty(Window.Property(clear.logo))'
                             and c.get('type') == 'label')
                self.assertEqual(logo.find('aspectratio').get('aligny'), 'bottom')
                self.assertEqual((logo.findtext('posy'), title.findtext('posy')), ('0', '0'))
                meta = next(c for c in root.iter('control') if c.get('type') == 'grouplist' and c.findtext('width') == '900'
                            and c.find('usecontrolcoords') is not None)
                self.assertEqual(meta.findtext('posy'), '175')
                offset = meta.find('animation')
                self.assertEqual((offset.get('end'), offset.get('condition')), ('0,5', '!String.IsEmpty(Window.Property(clear.logo))'))

    def test_detail_row_focus_keeps_the_leading_artwork_edge(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            for window in ('episodes', 'seasons', 'pre_play', 'artist'):
                root = render(theme, window)
                layouts = [layout for row in root.iter('control') if row.get('type') == 'fixedlist'
                           and 400 <= int(row.get('id', 0)) < 500 for layout in row.findall('focusedlayout')]
                rings = [control for layout in layouts for control in layout.iter('control')
                         if any(mask in control.findtext('texture', '') for mask in ('ring-mask-ar16x9', 'ring-mask-poster', 'ring-mask-square', 'role-selected-thin'))]
                self.assertTrue(rings, (theme, window))
                for ring in rings:
                    self.assertEqual(ring.findtext('posx'), '3', (window, ring.findtext('texture')))
                for layout in layouts:
                    for animation in layout.iter('animation'):
                        if animation.get('effect') == 'zoom' and animation.get('end') == '104':
                            self.assertEqual(animation.get('center').split(',')[0], '3', window)

    def test_rows_use_the_hero_baseline_without_a_clipping_parent(self):
        for theme, anchor in [('modern-2027', 486), ('modern-2027-compact', 396)]:
            with self.subTest(theme=theme):
                root = render(theme, 'home')
                parents = {child: parent for parent in root.iter() for child in parent}
                rows = root.find(".//control[@id='50']")
                self.assertEqual(rows.get('type'), 'group')
                self.assertEqual(int(rows.findtext('posy')), anchor)
                self.assertEqual(parents[rows].tag, 'controls')
                hero = root.find(".//control[@id='9100']")
                self.assertEqual(hero.find("control[@type='textbox']") is None, theme == 'modern-2027-compact')
                for group in (rows, hero):
                    slides = [a.get('end') for a in group.findall('animation')
                              if 'hide.section_tabs' in a.get('condition', '')]
                    if theme == 'modern-2027-compact':
                        expected = ['0,-102'] if group is hero else ['0,-80']
                    else:
                        expected = ['0,-40'] if group is hero else []
                    self.assertEqual(slides, expected)
                self.assertIsNone(root.find(".//control[@id='2119']"))
                for name in ('pre_play', 'episodes'):
                    self.assertTrue(any('Property(summary)' in c.findtext('label', '')
                                        for c in render(theme, name).iter('control')))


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
        modern2027 = render('modern-2027', 'home')
        loader = next(c for c in modern2027.iter('control')
                      if c.findtext('visible') == '!String.IsEmpty(Window.Property(loading.content))')
        self.assertEqual(len([s for s in loader.iter('label') if '34020' in s.text or '34021' in s.text]), 2)
