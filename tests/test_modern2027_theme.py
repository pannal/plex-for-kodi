"""
The PM4K theme's templates fit PM4K's windows.

The Modern (2027) theme brings Plex Uno's look as templates in templates/themes/modern-2027/. PM4K's
Python drives those windows, so each template must still contain every control the
window class uses, every image it references must ship with the add-on, and string
lookups must name the running add-on.
"""

import ast
import copy
import glob
import os
import re
import tempfile
import unittest

from tests import REPO_ROOT
from tests.base import MEDIA_DIR, make_engine

# ids a window class declares but only compares in onClick() or never uses: the PM4K look may leave these controls out
MAY_BE_MISSING = {
    "playlist": {303},  # OPTIONS_BUTTON_ID, only compared in onClick (playlist.py); Plex Uno's look has no Options button
    "music_current_playlist": {201},  # POSITION_IMAGE_ID, declared but never used
    # Home (201) and Search (202) in the header: the library shell (library.xml.tpl) has none, the sidebar's own
    # Home and Search entries doing their job - in every library view
    "posters": {201, 202},
    "posters-small": {201, 202},
    "posters-compact": {201, 202},
    "posters-small-compact": {201, 202},
    "squares": {201, 202},
    "listview-square": {201, 202},
    # OPTIONS_BUTTON_ID (ShowWindow's), only compared in onClick (subitems.py): Plex Uno's artist screen has More (303)
    # and no Options button
    "artist": {304},
    "genres": {201, 202},
    # INFO_BUTTON_ID, only compared in onClick/onFocus (subitems.py): Plex Uno's show screen has no Info button, its
    # summary opens instead
    "seasons": {301},
    # SETTINGS_BUTTON_ID (305), only compared in onClick: Plex Uno's episode screen has no playback settings button;
    # SEASONS_LIST_ID's 401: the Modern (2027) theme's season tabs are 205 (EpisodesWindow.useSeasonTabs())
    "episodes": {305, 401},
    # ROLES_LIST_ID: Plex Uno's post-play has no cast row (VideoPlayerWindow builds it only where the template has it)
    "video_player": {403},
    # DISCOVER_LIST_BASE_ID/DISCOVER_GROUP_BASE_ID: Plex Uno's person screen has no Discover rows - its credits are on
    # the Filmography screen (PersonWindow builds the rows only where the template has no Filmography button)
    "person": {401, 501},
    # PM4K's transport row (repeat, shuffle, prev, skip back, play/pause, stop, skip forward, next, playlist) and its
    # selection indicator group: Plex Uno's OSD has none - the Modern (2027) theme's player opens seekdialog_modern2027.Modern2027SeekDialog,
    # with Repeat and Shuffle as Settings rows and the play queue as a card row
    "seek_dialog": {203, 401, 402, 405, 406, 407, 408, 410},
}
THEME_DIR = os.path.join(REPO_ROOT, "resources", "skins", "Main", "1080i", "templates", "themes", "modern-2027")


def window_control_ids():
    """{template name: control ids its window class uses (*_ID constants, literal getControl/setFocusId ids), with
    those of the classes it extends in the same module: a view such as library.PostersSmallWindow is its own template
    but clicks and focuses the controls library.PostersWindow names}"""
    found = {}
    for path in glob.glob(os.path.join(REPO_ROOT, "lib", "windows", "*.py")):
        with open(path, encoding="utf-8") as fp:
            tree = ast.parse(fp.read())
        classes = {}
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            xml, ids = None, set()
            for st in node.body:
                if isinstance(st, ast.Assign) and len(st.targets) == 1 and isinstance(st.targets[0], ast.Name):
                    name, value = st.targets[0].id, st.value
                    if name == "xmlFile" and isinstance(value, ast.Constant):
                        xml = value.value
                    elif name.endswith("_ID") and isinstance(value, ast.Constant) and isinstance(value.value, int):
                        ids.add(value.value)
            for sub in ast.walk(node):
                if (
                    isinstance(sub, ast.Call)
                    and getattr(sub.func, "attr", "") in ("getControl", "setFocusId")
                    and sub.args
                    and isinstance(sub.args[0], ast.Constant)
                    and isinstance(sub.args[0].value, int)
                ):
                    ids.add(sub.args[0].value)
            classes[node.name] = (xml, ids, [base.id for base in node.bases if isinstance(base, ast.Name)])

        def inherited(name, seen=()):
            if name not in classes or name in seen:
                return set()
            _xml, ids, bases = classes[name]
            return ids.union(*(inherited(base, seen + (name,)) for base in bases))

        for name, (xml, _ids, _bases) in classes.items():
            if xml and xml.startswith("script-plex-"):
                found.setdefault(xml[len("script-plex-") : -len(".xml")], set()).update(inherited(name))
    return found


class Modern2027ThemeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        cls.engine = make_engine(tempfile.mkdtemp(prefix="um4k-modern-2027-"))
        theme_dir = cls.engine.theme_dir("modern-2027")

        def compiled(theme, dirs):
            data = prepare_template_data(theme, copy.deepcopy(TEMPLATE_CONTEXTS))
            cls.engine.prepare_loader([cls.engine.custom_template_dir] + dirs + [cls.engine.template_dir])
            names = cls.engine.templates_in(theme_dir) if dirs else cls.engine.TEMPLATES
            return {n: cls.engine.compile(f"script-plex-{n}.xml.tpl", data) for n in names}

        cls.modern2027 = compiled("modern-2027", [theme_dir])
        cls.base = compiled("modern-colored", [])

    def test_the_compact_poster_views_are_the_small_poster_grid(self):
        # Plex Uno has no compact variant: both compact views (ten across) show its small-poster grid
        for name in ("posters-compact", "posters-small-compact"):
            self.assertEqual(self.modern2027[name], self.modern2027["posters-small"], name)

    def test_the_big_confirm_box_is_the_confirm_box(self):
        # sized to its message by OptionsDialog.fitFrame(), up to 12 lines, then it scrolls
        self.assertEqual(self.modern2027["options_dialog_big"], self.modern2027["options_dialog"])

    def test_every_modern2027_window_has_the_controls_its_python_uses(self):
        missing = {}
        for name, ids in window_control_ids().items():
            if name not in self.modern2027 or name not in self.base:
                continue
            modern2027_ids = {int(i) for i in re.findall(r'\bid="(\d+)"', self.modern2027[name])}
            base_ids = {int(i) for i in re.findall(r'\bid="(\d+)"', self.base[name])}
            gone = sorted(i for i in ids if i in base_ids and i not in modern2027_ids and i not in MAY_BE_MISSING.get(name, ()))
            if gone:
                missing[name] = gone
        self.assertEqual(missing, {})

    def test_the_library_views_move_focus_only_to_their_own_controls(self):
        # Plex Uno's view button is 331; PM4K's library clicks and focuses 304 (PostersWindow.VIEWTYPE_BUTTON_ID).
        # A move to an id the window doesn't have leaves the focus where it is.
        # Home's server-unavailable notice: the shared sidebar (includes/sidebar.xml.tpl) moves there only while
        # Home sets server.unavailable
        elsewhere = {2600}
        dead = {}
        views = ("posters", "posters-small", "posters-compact", "posters-small-compact", "squares", "listview-square")
        for name in views:
            xml = self.modern2027[name]
            ids = {int(i) for i in re.findall(r'\bid="(\d+)"', xml)}
            targets = {int(t) for t in re.findall(r"<on(?:left|right|up|down)(?: [^>]*)?>\s*(\d+)\s*</on", xml)}
            gone = sorted(targets - ids - elsewhere)
            if gone:
                dead[name] = gone
        self.assertEqual(dead, {})

    def test_every_image_the_modern2027_templates_use_ships(self):
        refs = set()
        for xml in self.modern2027.values():
            refs.update(re.findall(r"script\.plex/[A-Za-z0-9_\-./]+?\.(?:png|jpg|gif)", xml))
        missing = sorted(r for r in refs if not os.path.exists(os.path.join(MEDIA_DIR, r)))
        self.assertEqual(missing, [])

    def test_modern2027_templates_name_the_running_addon(self):
        bad = []
        for root, _dirs, files in os.walk(THEME_DIR):
            for name in files:
                with open(os.path.join(root, name), encoding="utf-8") as fp:
                    text = fp.read()
                if "$ADDON[script.plexmod" in text or "addon_data/script.plexmod/" in text:
                    bad.append(name)
        self.assertEqual(bad, [])
