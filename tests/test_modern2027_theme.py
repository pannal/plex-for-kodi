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
from xml.etree import ElementTree as ET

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
    # Modern (2027) opens the artist summary from the hero and omits the separate Info button.
    "artist": {301},
    "genres": {201, 202},
    # INFO_BUTTON_ID, only compared in onClick/onFocus (subitems.py): Plex Uno's show screen has no Info button, its
    # summary opens instead
    "seasons": {301},
    # SEASONS_LIST_ID's 401: the Modern (2027) theme's season tabs are 205 (EpisodesWindow.useSeasonTabs())
    "episodes": {401},
    # ROLES_LIST_ID: Plex Uno's post-play has no cast row (VideoPlayerWindow builds it only where the template has it)
    "video_player": {200, 201, 202, 204, 403},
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
            # every window the theme writes (its own and the base ones it doesn't replace), as apply() does
            names = cls.engine.templates_for(theme) if dirs else cls.engine.TEMPLATES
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
            optional = set(MAY_BE_MISSING.get(name, ()))
            if 9001 in modern2027_ids:  # SidebarMixin handles Home and Search in the rail.
                optional.update((201, 202))
            gone = sorted((ids & base_ids) - modern2027_ids - optional)
            if gone:
                missing[name] = gone
        self.assertEqual(missing, {})

    def test_the_library_views_move_focus_only_to_their_own_controls(self):
        # Plex Uno's view button is 331; PM4K's library clicks and focuses 304 (PostersWindow.VIEWTYPE_BUTTON_ID).
        # A move to an id the window doesn't have leaves the focus where it is.
        dead = {}
        views = ("posters", "posters-small", "posters-compact", "posters-small-compact", "squares", "listview-square")
        for name in views:
            xml = self.modern2027[name]
            ids = {int(i) for i in re.findall(r'\bid="(\d+)"', xml)}
            targets = {int(t) for t in re.findall(r"<on(?:left|right|up|down)(?: [^>]*)?>\s*(\d+)\s*</on", xml)}
            gone = sorted(targets - ids)
            if gone:
                dead[name] = gone
        self.assertEqual(dead, {})

    def test_detail_headers_and_sidebar_navigation(self):
        for name, xml in self.modern2027.items():
            root = ET.fromstring(xml)
            rail = root.find(".//control[@id='9001']")
            if rail is None:
                continue
            with self.subTest(window=name):
                header = root.find(".//control[@id='200']")
                if header is not None:
                    self.assertIsNone(header.find(".//control[@id='201']"))
                    self.assertIsNone(header.find(".//control[@id='202']"))
                ids = {c.get('id') for c in root.iter('control')}
                for nav in root.iter():
                    if nav.tag in ('defaultcontrol', 'onleft', 'onright', 'onup', 'ondown') and (nav.text or '').isdigit():
                        self.assertIn(nav.text, ids)
        for name in ('seasons', 'episodes'):
            root = ET.fromstring(self.modern2027[name])
            self.assertIsNotNone(root.find(".//control[@id='200']/control[@type='list'][@id='205']"))
        self.assertIsNotNone(ET.fromstring(self.base['pre_play']).find(".//control[@id='201']"))

    def test_badges_and_ratings_use_the_rendered_text_width(self):
        for name in ('pre_play', 'pre_play-wl', 'seasons', 'episodes'):
            root = ET.fromstring(self.modern2027[name])
            with self.subTest(window=name):
                labels = [c for c in root.iter('control') if 'Property(ratings.' in c.findtext('label', '')]
                self.assertEqual(len(labels), 6)
                self.assertTrue(all(c.findtext('width') == 'auto' for c in labels))

    def test_detail_ratings_and_classification_badges(self):
        from lib import util
        for raw, label in [('de/16', 'FSK 16'), ('FSK-12', 'FSK 12'), ('us/PG-13', 'PG-13'), ('16', '16'), ('', '')]:
            self.assertEqual(util.classificationLabel(raw), label)
        for name in ('pre_play', 'pre_play-wl', 'seasons', 'episodes'):
            root = ET.fromstring(self.modern2027[name])
            row = next(c for c in root.iter('control') if 'Property(ratings.1)' in c.findtext('visible', '')
                       and 'Property(rating.stars)' in c.findtext('visible', ''))
            self.assertEqual(row.findtext('posy'), '210' if name == 'episodes' else '224')
            badge = next(c for c in root.iter('control') if 'Property(content.rating)' in c.findtext('label', ''))
            self.assertEqual(badge.get('type'), 'button')
            self.assertEqual(badge.findtext('enable'), 'false')
            self.assertEqual(badge.findtext('width'), 'auto')
            self.assertEqual(badge.findtext('font'), 'font20')
            self.assertEqual(badge.findtext('aligny'), 'top')
            self.assertEqual(int(badge.findtext('posy')) + int(badge.findtext('textoffsety')), 0)

    def test_codec_pills_share_the_row_before_scrolling(self):
        for name, origin, source in [('pre_play', 52, 'Window.Property'),
                                     ('episodes', 60, 'Container(400).ListItem.Property')]:
            root = ET.fromstring(self.modern2027[name])
            group = next(c for c in root.iter('control') if c.find("control[@id='7800']") is not None)
            sizes = []
            for index, row in enumerate(c for c in group.findall('control') if c.find('visible') is not None):
                width = int(row.findtext('width'))
                self.assertEqual(origin + int(group.findtext('posx')), 113)
                self.assertEqual(row.findtext('align'), 'left')
                probe = group.find("control[@id='{}']".format(7800 + index))
                expected = []
                if index:
                    expected.append('Container({}).HasNext'.format(7799 + index))
                if probe is not None:
                    expected.append('!Container({}).HasNext'.format(7800 + index))
                    self.assertLess(int(probe.findtext('posy')), -1080)
                self.assertEqual(row.findtext('visible'), ' + '.join(expected))
                for i, (pill, prop) in enumerate(zip(row.findall('control'), ('video.res', 'audio', 'subtitles'))):
                    background = pill.find(".//control[@type='button']")
                    marquee = pill.find("control/control[@type='label']")
                    spacer = pill.find("control[@type='label']")
                    self.assertIn('{}({})'.format(source, prop), marquee.findtext('label'))
                    self.assertEqual(background.findtext('label'), marquee.findtext('label'))
                    self.assertEqual(spacer.findtext('label'), marquee.findtext('label'))
                    self.assertEqual(marquee.findtext('scroll'), 'true')
                    self.assertIsNone(pill.find(".//control[@type='fadelabel']"))
                    padding = 2 * float(background.findtext('textoffsetx'))
                    limit = int(background.find('width').get('max'))
                    self.assertEqual(int(marquee.findtext('width')) + padding, limit)
                    self.assertEqual(padding, int(pill.findtext('control/width')))
                    if probe is not None:
                        measure = probe.findall('control')[i]
                        for tag in ('font', 'textoffsetx', 'label', 'visible'):
                            self.assertEqual(measure.findtext(tag), background.findtext(tag))
                        self.assertEqual(measure.find('width').attrib, background.find('width').attrib)
                sizes.append(limit)
            self.assertEqual(width, 1300)
            self.assertLessEqual(max(a - b for a, b in zip(sizes, sizes[1:])), width // 12 + 3)
            self.assertEqual(sizes[0], width)
            self.assertEqual(sorted(sizes, reverse=True), sizes)
            self.assertLessEqual(sizes[-1] * 3 + 2 * int(row.findtext('itemgap')), width)

    def test_detail_more_buttons_open_the_modern_action_cards(self):
        from unittest import mock
        from lib.windows import dialog, episodes, preplay, subitems, tracks
        from tests.test_item_watch_together import video

        for cls in (preplay.PrePlayWindow, episodes.EpisodesWindow, subitems.ShowWindow,
                    subitems.ArtistWindow, tracks.AlbumWindow):
            win = cls.__new__(cls)
            win.hasResumeButtons = win.hasSeasonTabs = win.hasSummaryButton = True
            win.mediaItem = win.video = win.show_ = win.album = video('movie')
            win.season = None
            win.episodeListControl = mock.Mock()
            win.episodeListControl.getSelectedItem.return_value = None
            with self.subTest(window=cls), mock.patch.object(preplay.plexapp, 'ACCOUNT', mock.Mock(isAdmin=False)), \
                    mock.patch.object(dialog, 'showOptionsDialog', return_value=None) as menu:
                win.optionsButtonClicked()
                self.assertTrue(menu.call_args.kwargs['menu'])
                self.assertTrue(menu.call_args.args[1])

    def test_episode_badges_share_home_height_and_leave_room_for_long_numbers(self):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        context = copy.deepcopy(TEMPLATE_CONTEXTS)
        context['indicators']['START'] = {'INHERIT': 'modern'}
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-episode-badges-'))
        engine.prepare_loader([engine.theme_dir('modern-2027'), engine.template_dir])
        xml = ET.fromstring(engine.compile('script-plex-episodes.xml.tpl', prepare_template_data('modern-2027', context)))
        for name in ('itemlayout', 'focusedlayout'):
            tiles = xml.find(".//control[@id='400']").find(name)
            badge = next(c for c in tiles.iter('control') if c.findtext('visible') == '!String.IsEmpty(ListItem.Property(episode.number))')
            watched = next(c for c in tiles.iter('control') if c.findtext('texture', '').endswith('/badge-mask-tr.png')
                           and c.find('texture').get('flipx') is None)
            self.assertEqual((watched.findtext('width'), watched.findtext('height')), ('40', '32'))
            self.assertEqual([g.findtext("control[@type='image']/width") for g in badge.findall('control')],
                             [watched.findtext('width'), '50', '60', '96'])
            for group in badge.findall('control'):
                bg, number = group.findall('control')
                self.assertEqual(bg.findtext('height'), watched.findtext('height'))
                self.assertEqual(bg.findtext('colordiffuse'), watched.findtext('colordiffuse'))
                self.assertEqual(bg.find('texture').get('flipx'), 'true')
                self.assertEqual(number.findtext('label'), '$INFO[ListItem.Property(episode.number)]')
                self.assertEqual(number.findtext('font'), 'font32_title')

    def test_movie_action_row_lines_up_with_its_focus_highlight(self):
        for name in ('pre_play', 'pre_play-wl'):
            root = ET.fromstring(self.modern2027[name])
            row = root.find(".//control[@id='300']")
            self.assertEqual([x.text for x in row.findall('onup')], ['noop'])
            self.assertIsNone(root.find(".//control[@id='350']"))
            self.assertEqual(row.findtext('itemgap'), '0')
            for button in row.findall("control[@type='button']"):
                self.assertEqual(button.findtext('width'), '70')
                self.assertEqual(button.findtext('height'), '70')
                self.assertEqual(button.find('hitrect').attrib, dict(x='5', y='5', w='60', h='60'))
            play = row.find("control[@id='302']")
            pill, border, icon = row.find("control[@id='3020']").findall("control[@type='image']")
            self.assertEqual(border.findtext('posx'), pill.findtext('posx'))
            self.assertEqual(border.findtext('width'), pill.findtext('width'))
            self.assertEqual(int(play.findtext('width')) + int(icon.findtext('posx')), 0)
            self.assertEqual(play.findtext('texturenofocus'), icon.findtext('texture'))
            self.assertEqual(icon.findtext('texture'), 'script.plex/modern-2027/buttons/player/modern/play.png')
            left = int(row.findtext('posx')) + int(play.findtext('width')) + int(pill.findtext('posx'))
            summary = next(c for c in root.iter('control') if c.findtext('label') == '$INFO[Window.Property(summary)]')
            self.assertEqual(left, int(summary.findtext('posx')))

    def test_home_sidebar_right_enters_the_visible_top_hub_after_a_section_change(self):
        root = ET.fromstring(self.modern2027['home'])
        rows = root.find(".//control[@id='50']").findall("control[@type='group']")
        for control_id in ('101', '201', '202', '203'):
            nav = root.find(".//control[@id='{}']".format(control_id)).findall('onright')
            # After a section change hub.focus is empty. Enumerating all visible rows in
            # display order also covers a hidden/empty first hub. Entering the same section
            # from a lower row still falls through to Kodi's remembered focus.
            candidates = [(n.get('condition'), n.text) for n in nav if 'hub.focus' in n.get('condition', '')]
            self.assertEqual(candidates, [
                ('!Integer.IsGreater(Window.Property(hub.focus),0) + Control.IsVisible({})'.format(row.get('id')),
                 row.findtext('defaultcontrol')) for row in rows
            ])
            self.assertEqual(nav[-1].text, '50')
            self.assertTrue(candidates)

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
