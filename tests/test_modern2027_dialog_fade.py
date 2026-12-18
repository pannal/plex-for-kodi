"""
The Modern (2027) theme's pop-ups fade out as they close (includes/dialog_close_fade.xml.tpl: a WindowClose animation on the
window, so the frame, its dim and any panel beside it go together), as Kodi's own dialogs do. Each pop-up's template
fills the window_animation block, which base.xml.tpl must have for it to render at all. PM4K's themes have no such
fade and keep none: the card list, shared with them, includes it only where the theme ships it.
"""

import os
import tempfile
import xml.etree.ElementTree as ET

from .base import KodiTestCase, make_engine

FADING = ('options_dialog', 'settings_select_dialog', 'wide_select_dialog', 'user_menu', 'artist_info_dialog',
          'media_details_dialog', 'video_settings_dialog', 'settings_picker', 'card_list',
          'dropdown', 'dropdown_header')


def render(theme, overrides=None):
    """Every window the theme writes, its own templates too: {name: xml text}."""
    rendered = {}
    with tempfile.TemporaryDirectory(prefix='um4k-fade-') as target:
        engine = make_engine(target)
        if overrides:
            engine.context.setdefault('core', {}).update(overrides)
        engine.apply(theme, lambda at, steps, message: None)
        for name in os.listdir(engine.target_dir):
            if name.startswith('script-plex-') and name.endswith('.xml'):
                with open(os.path.join(engine.target_dir, name), 'r', encoding='utf-8') as fp:
                    rendered[name[len('script-plex-'):-len('.xml')]] = fp.read()
    return rendered


def closeFades(xml):
    window = ET.fromstring(xml)
    return [a for a in window.findall('animation') if (a.text or '').strip() == 'WindowClose']


class DialogFadeTest(KodiTestCase):
    def test_the_modern2027_pop_ups_fade_out(self):
        rendered = render('modern-2027')
        for name in FADING:
            fades = closeFades(rendered[name])
            self.assertEqual(len(fades), 1, name)
            self.assertEqual(fades[0].get('effect'), 'fade', name)

    def test_no_crossfade_keeps_dialog_fade(self):
        # The fade is the AM6B redraw workaround, not decoration: "no crossfade" only drops the panel's crossfade.
        rendered = render('modern-2027', overrides={'panel_crossfade': False})
        for name in FADING:
            fades = closeFades(rendered[name])
            self.assertEqual(len(fades), 1, name)
            self.assertEqual(fades[0].get('effect'), 'fade', name)

    def test_focused_menu_rows_use_opaque_text(self):
        # The focus colour is clamped to 4.5:1 against opaque white only (menu_colors._clamp_focus_contrast).
        rendered = render('modern-2027')
        for name in ('options_dialog', 'settings_select_dialog', 'wide_select_dialog', 'card_list'):
            for layout in ET.fromstring(rendered[name]).iter('focusedlayout'):
                for label in layout.iter('control'):
                    # a section heading row never shows the focus pill: it sits on the surface
                    if label.findtext('visible') == '!String.IsEmpty(ListItem.Property(group))':
                        continue
                    for colour in label.findall('textcolor'):
                        self.assertEqual(colour.text.upper(), 'FFFFFFFF', name)

    def test_right_on_a_more_row_stays_for_its_submenu(self):
        # Kodi moves the focus before onAction: an unconditional 101 would take Right to the scrollbar
        # first, and the picker's own Right (dialog.handleFloatingMenuAction) would never open the row.
        more = '!String.IsEmpty(Container(100).ListItem.Property(more))'
        plain = 'String.IsEmpty(Container(100).ListItem.Property(more))'
        rendered = render('modern-2027')
        for name in ('settings_select_dialog', 'wide_select_dialog', 'user_menu'):
            lists = [c for c in ET.fromstring(rendered[name]).iter('control') if c.get('id') == '100']
            on_right = {o.get('condition'): o.text for o in lists[0].findall('onright')}
            self.assertEqual(on_right, {more: 'noop', plain: '101'}, name)

    def test_about_panel_fades_in_but_does_not_fade_out_its_cleared_text(self):
        # Hidden would keep the panel up for its 150 ms with the label already empty (about.value is cleared on the move)
        rendered = render('modern-2027')
        about = [c for c in ET.fromstring(rendered['settings_picker']).iter('control') if c.get('id') == '310'][0]
        animations = [(a.text or '').strip() for a in about.findall('animation')]
        self.assertEqual(animations, ['Visible'])

    def test_pm4ks_themes_keep_none(self):
        rendered = render('modern')
        for name in ('card_list', 'options_dialog', 'settings_select_dialog', 'dropdown', 'dropdown_header'):
            self.assertEqual(closeFades(rendered[name]), [], name)
