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

FADING = ('options_dialog', 'settings_select_dialog', 'user_menu', 'artist_info_dialog', 'media_details_dialog',
          'video_settings_dialog', 'settings_picker', 'card_list')


def render(theme):
    """Every window the theme writes, its own templates too: {name: xml text}."""
    engine = make_engine(tempfile.mkdtemp(prefix='um4k-fade-'))
    engine.apply(theme, lambda at, steps, message: None)
    rendered = {}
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

    def test_pm4ks_themes_keep_none(self):
        rendered = render('modern')
        for name in ('card_list', 'options_dialog', 'settings_select_dialog'):
            self.assertEqual(closeFades(rendered[name]), [], name)
