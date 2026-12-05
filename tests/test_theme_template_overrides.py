"""
A theme can ship its own templates, found before the base templates.

PM4K's themes only changed parameters (colours, sizes) of one shared set of templates.
A theme that changes layouts (Plex Uno's look) needs its own templates and includes:
templates/themes/<theme>/ is searched first, base templates fill in the rest, and
templates that exist only in the theme are compiled too.
"""

import os
import shutil
import tempfile

from tests.base import make_engine

from .base import KodiTestCase


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        fp.write(text)


class ThemeTemplateOverridesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.root = tempfile.mkdtemp(prefix="um4k-themes-")
        self.tpl = os.path.join(self.root, "templates")
        self.out = os.path.join(self.root, "out")
        os.makedirs(self.out)
        write(os.path.join(self.tpl, "script-plex-a.xml.tpl"), 'base-a {% include "includes/part.xml.tpl" %}')
        write(os.path.join(self.tpl, "script-plex-b.xml.tpl"), "base-b")
        write(os.path.join(self.tpl, "includes", "part.xml.tpl"), "base-part")
        theme = os.path.join(self.tpl, "themes", "uno")
        write(os.path.join(theme, "script-plex-b.xml.tpl"), 'uno-b {% include "includes/part.xml.tpl" %}')
        write(os.path.join(theme, "includes", "part.xml.tpl"), "uno-part")
        write(os.path.join(theme, "script-plex-c.xml.tpl"), "uno-only-c")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        super().tearDown()

    def rendered(self, theme):
        from lib.templating.context import TEMPLATE_CONTEXTS

        context = dict(TEMPLATE_CONTEXTS)
        context["themes"] = dict(TEMPLATE_CONTEXTS["themes"], uno={"INHERIT": "modern-colored"})
        engine = make_engine(self.out, template_dir=self.tpl, context=context)
        engine.apply(theme, lambda *args: None)
        result = {}
        for name in sorted(os.listdir(self.out)):
            if name.endswith(".xml"):
                with open(os.path.join(self.out, name), encoding="utf-8") as fp:
                    result[name] = fp.read().strip()
        return result

    def test_theme_templates_and_includes_win_over_base(self):
        out = self.rendered("uno")
        self.assertEqual(out["script-plex-a.xml"], "base-a uno-part")
        self.assertEqual(out["script-plex-b.xml"], "uno-b uno-part")

    def test_child_inherits_windows_and_can_override_an_include(self):
        write(os.path.join(self.tpl, 'themes', 'uno-compact', 'includes', 'part.xml.tpl'), 'compact-part')
        out = self.rendered('uno-compact')
        self.assertEqual(out['script-plex-b.xml'], 'uno-b compact-part')
        self.assertEqual(out['script-plex-c.xml'], 'uno-only-c')

    def test_templates_only_in_the_theme_are_compiled(self):
        self.assertEqual(self.rendered("uno")["script-plex-c.xml"], "uno-only-c")

    def test_templates_for_lists_what_apply_writes(self):
        from lib.templating.context import TEMPLATE_CONTEXTS

        engine = make_engine(self.out, template_dir=self.tpl, context=dict(TEMPLATE_CONTEXTS))
        self.assertEqual(sorted(engine.templates_for("uno")), ["a", "b", "c"])
        self.assertEqual(sorted(engine.templates_for("modern-colored")), ["a", "b"])

    def test_other_themes_still_use_base_templates_only(self):
        out = self.rendered("modern-colored")
        self.assertEqual(out["script-plex-a.xml"], "base-a base-part")
        self.assertEqual(out["script-plex-b.xml"], "base-b")
        self.assertNotIn("script-plex-c.xml", out)
