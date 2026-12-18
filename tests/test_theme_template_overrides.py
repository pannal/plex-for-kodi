"""
A theme can ship its own templates, found before the base templates.

PM4K's themes only changed parameters (colours, sizes) of one shared set of templates.
A theme that changes layouts (Plex Uno's look) needs its own templates and includes:
templates/themes/<theme>/ is searched first, base templates fill in the rest, and
templates that exist only in the theme are compiled too.
"""

import copy
import os
import re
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
        theme = os.path.join(self.tpl, "themes", "modern-2027")
        write(os.path.join(theme, "script-plex-b.xml.tpl"), 'modern-2027-b {% include "includes/part.xml.tpl" %}')
        write(os.path.join(theme, "includes", "part.xml.tpl"), "modern-2027-part")
        write(os.path.join(theme, "script-plex-c.xml.tpl"), "modern-2027-only-c")

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)
        super().tearDown()

    def rendered(self, theme):
        from lib.templating.context import TEMPLATE_CONTEXTS

        context = dict(TEMPLATE_CONTEXTS)
        context["themes"] = dict(TEMPLATE_CONTEXTS["themes"], modern2027={"INHERIT": "modern-colored"})
        engine = make_engine(self.out, template_dir=self.tpl, context=context)
        engine.apply(theme, lambda *args: None)
        result = {}
        for name in sorted(os.listdir(self.out)):
            if name.endswith(".xml"):
                with open(os.path.join(self.out, name), encoding="utf-8") as fp:
                    result[name] = fp.read().strip()
        return result

    def test_theme_templates_and_includes_win_over_base(self):
        out = self.rendered("modern-2027")
        self.assertEqual(out["script-plex-a.xml"], "base-a modern-2027-part")
        self.assertEqual(out["script-plex-b.xml"], "modern-2027-b modern-2027-part")

    def test_child_inherits_windows_and_can_override_an_include(self):
        write(os.path.join(self.tpl, 'themes', 'modern-2027-compact', 'includes', 'part.xml.tpl'), 'compact-part')
        out = self.rendered('modern-2027-compact')
        self.assertEqual(out['script-plex-b.xml'], 'modern-2027-b compact-part')
        self.assertEqual(out['script-plex-c.xml'], 'modern-2027-only-c')

    def test_a_theme_window_can_extend_the_base_window_of_its_name(self):
        write(
            os.path.join(self.tpl, "script-plex-d.xml.tpl"),
            '{% block top %}base-top{% endblock %} {% include "includes/part.xml.tpl" %}',
        )
        write(
            os.path.join(self.tpl, "themes", "modern-2027", "script-plex-d.xml.tpl"),
            '{% extends "base:script-plex-d.xml.tpl" %}{% block top %}modern-2027-top{% endblock %}',
        )
        self.assertEqual(self.rendered("modern-2027")["script-plex-d.xml"], "modern-2027-top modern-2027-part")
        self.assertEqual(self.rendered("modern-colored")["script-plex-d.xml"], "base-top base-part")

    def test_templates_only_in_the_theme_are_compiled(self):
        self.assertEqual(self.rendered("modern-2027")["script-plex-c.xml"], "modern-2027-only-c")

    def test_templates_for_lists_what_apply_writes(self):
        from lib.templating.context import TEMPLATE_CONTEXTS

        engine = make_engine(self.out, template_dir=self.tpl, context=dict(TEMPLATE_CONTEXTS))
        self.assertEqual(sorted(engine.templates_for("modern-2027")), ["a", "b", "c"])
        self.assertEqual(sorted(engine.templates_for("modern-colored")), ["a", "b"])

    def test_other_themes_still_use_base_templates_only(self):
        out = self.rendered("modern-colored")
        self.assertEqual(out["script-plex-a.xml"], "base-a base-part")
        self.assertEqual(out["script-plex-b.xml"], "base-b")
        self.assertNotIn("script-plex-c.xml", out)


class ShippedThemeWindowsTest(KodiTestCase):
    """
    Every window a theme ships changes what the theme renders. A copy of a base window only hides it: later fixes to
    the base window would never reach the theme. A theme that changes a few spots extends the base window instead
    ({% extends "base:<name>" %}) and overrides only those blocks.
    """

    def test_every_theme_window_renders_differently_from_the_base_window_it_hides(self):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        def normalized(xml):
            return re.sub(r"\s+", " ", xml).strip()

        engine = make_engine(self.mktemp())
        themed = [theme for theme in sorted(TEMPLATE_CONTEXTS["themes"]) if engine.theme_dir(theme)]
        self.assertIn("modern-2027", themed)
        for theme in themed:
            engine.prepare_loader([engine.custom_template_dir] + engine.theme_dirs(theme) + [engine.template_dir])
            data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
            for name in engine.templates_in(engine.theme_dir(theme)):
                if name not in engine.TEMPLATES:
                    continue
                fn = "script-plex-{0}.xml.tpl".format(name)
                with self.subTest(theme=theme, window=name):
                    same = normalized(engine.compile(fn, data)) == normalized(engine.compile("base:" + fn, data))
                    self.assertFalse(same, "{0} renders the same as the base window it hides".format(fn))
