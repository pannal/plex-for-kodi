"""Modern (2027) screens clear the whole frame to an opaque colour before drawing.

Their colour panel (includes/background_panel.xml.tpl) is a texture Python sets after the window opens, absent for an
item without colours and partly transparent while it crossfades, so it can't stand in for the clear. A window whose
<backgroundcolor> is transparent or an $INFO isn't cleared by stock Kodi 21 (CGUIWindow::ClearBackground clears only a
non-zero colour; an $INFO is empty on a window's first frames and resolves against the topmost dialog while one is open),
and wherever the panel isn't drawn, the swap chain's older frames show through, alternating: the "double flash" on
Windows and x86 LibreELEC. The classic themes draw an opaque full-screen base image instead and keep their $INFO clear.
"""

import copy
import re
import xml.etree.ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True

from .base import KodiTestCase, make_engine  # noqa: E402

OPAQUE = re.compile(r'^(0x)?ff[0-9a-f]{6}$', re.IGNORECASE)
PANEL_IDS = ('2109', '2110')


def rendered(theme, target_dir):
    from lib.templating.context import TEMPLATE_CONTEXTS
    from lib.templating.core import prepare_template_data

    engine = make_engine(target_dir)
    engine.prepare_loader([engine.custom_template_dir] + engine.theme_dirs(theme) + [engine.template_dir])
    data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
    for name in engine.templates_for(theme):
        yield name, ET.fromstring(engine.compile(f'script-plex-{name}.xml.tpl', data))


def draws_colour_panel(root):
    return any(c.get('id') in PANEL_IDS for c in root.iter('control'))


class WindowClearTest(KodiTestCase):
    def test_every_screen_on_the_colour_panel_clears_to_an_opaque_colour(self):
        for theme in ('modern-2027', 'modern-2027-compact'):
            checked = []
            for name, root in rendered(theme, self.mktemp()):
                if not draws_colour_panel(root):
                    continue
                checked.append(name)
                with self.subTest(theme=theme, window=name):
                    self.assertRegex(root.findtext('backgroundcolor') or '', OPAQUE)
            self.assertIn('home', checked)
            self.assertIn('see_more_poster', checked)

    def test_classic_themes_keep_their_settings_driven_clear(self):
        for theme in ('classic', 'modern', 'modern-colored', 'modern-dotted'):
            homes = [root for name, root in rendered(theme, self.mktemp()) if name == 'home']
            with self.subTest(theme=theme):
                self.assertEqual(
                    [r.findtext('backgroundcolor') for r in homes], ['$INFO[Window.Property(background_colour)]']
                )
