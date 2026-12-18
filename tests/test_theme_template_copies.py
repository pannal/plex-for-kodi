"""
A theme writes each piece of its markup once. A theme file that repeats a long run of lines from the base file it
replaces, or from another theme file, is a partial copy: a later fix to one copy never reaches the other. Share
the markup instead: an include, a loop, or {% extends "base:<name>" %} overriding only the blocks that change.

ALLOWED lists the copies shipped before this check, with the lines each still copies. Those numbers may only go
down: a file that copies more fails, and a file that copies less fails until its number is lowered to match.
"""

import os

from .base import TEMPLATE_DIR, KodiTestCase

# this many non-blank lines in a row, the same in two files (whitespace aside), are a copied block
RUN = 10

# {theme file, relative to templates/themes: (lines copied from the base file of the same name,
#                                              lines shared with other theme files)}
ALLOWED = {
    "modern-2027/includes/album_track_row.xml.tpl": (0, 38),
    "modern-2027/includes/artist_album_row.xml.tpl": (0, 73),
    "modern-2027/includes/grid_tile_ar16x9.xml.tpl": (0, 14),
    "modern-2027/includes/grid_tile_poster.xml.tpl": (0, 10),
    "modern-2027/includes/grid_tile_square.xml.tpl": (0, 36),
    "modern-2027/includes/hub_focusedlayout_ar16x9.xml.tpl": (0, 29),
    "modern-2027/includes/hub_focusedlayout_square.xml.tpl": (0, 71),
    "modern-2027/includes/hub_itemlayout_ar16x9.xml.tpl": (0, 19),
    "modern-2027/includes/hub_itemlayout_poster.xml.tpl": (0, 10),
    "modern-2027/includes/hub_itemlayout_square.xml.tpl": (0, 61),
    "modern-2027/includes/library_tile_ar16x9.xml.tpl": (0, 14),
    "modern-2027/includes/music_player_buttons.xml.tpl": (11, 0),
    "modern-2027/includes/playlist_row.xml.tpl": (0, 38),
    "modern-2027/includes/pp_meta_row.xml.tpl": (0, 22),
    "modern-2027/includes/watched_indicator.xml.tpl": (11, 0),
    "modern-2027/includes/wl_availability.xml.tpl": (31, 0),
    "modern-2027/library.xml.tpl": (66, 64),
    "modern-2027/library_posters.xml.tpl": (15, 121),
    "modern-2027/script-plex-album.xml.tpl": (0, 70),
    "modern-2027/script-plex-artist.xml.tpl": (0, 117),
    "modern-2027/script-plex-collection.xml.tpl": (0, 25),
    "modern-2027/script-plex-episodes.xml.tpl": (0, 44),
    "modern-2027/script-plex-filmography.xml.tpl": (0, 27),
    "modern-2027/script-plex-genres.xml.tpl": (20, 0),
    "modern-2027/script-plex-listview-square.xml.tpl": (0, 159),
    "modern-2027/script-plex-person.xml.tpl": (10, 10),
    "modern-2027/script-plex-playlist.xml.tpl": (0, 75),
    "modern-2027/script-plex-posters-small.xml.tpl": (24, 47),
    "modern-2027/script-plex-posters.xml.tpl": (0, 34),
    "modern-2027/script-plex-seasons.xml.tpl": (0, 11),
    "modern-2027/script-plex-squares.xml.tpl": (36, 146),
    "modern-2027/script-plex-video_player.xml.tpl": (10, 32),
}


def lines(path):
    """The file's non-blank lines, each with its whitespace collapsed."""
    with open(path, encoding="utf-8") as fp:
        return [" ".join(line.split()) for line in fp if line.strip()]


def runs(text):
    """Every RUN consecutive lines of text, with the index of the first."""
    return [(start, tuple(text[start:start + RUN])) for start in range(len(text) - RUN + 1)]


def copied_lines(template_dir):
    """{theme file: (lines from its base namesake, lines shared with other theme files)} for each file that copies."""
    themes_dir = os.path.join(template_dir, "themes")
    theme_files = {}
    for folder, _, names in os.walk(themes_dir):
        for name in names:
            if name.endswith(".tpl"):
                path = os.path.join(folder, name)
                theme_files[os.path.relpath(path, themes_dir).replace(os.sep, "/")] = lines(path)

    files_with_run = {}
    for name, text in theme_files.items():
        for _, run in runs(text):
            files_with_run.setdefault(run, set()).add(name)

    copies = {}
    for name, text in theme_files.items():
        # "<theme>/includes/x.xml.tpl" replaces the base "includes/x.xml.tpl"
        base = os.path.join(template_dir, *name.split("/")[1:])
        base_runs = set(run for _, run in runs(lines(base))) if os.path.isfile(base) else set()
        from_base, shared = set(), set()
        for start, run in runs(text):
            if run in base_runs:
                from_base.update(range(start, start + RUN))
            if files_with_run[run] != {name}:
                shared.update(range(start, start + RUN))
        if from_base or shared:
            copies[name] = (len(from_base), len(shared))
    return copies


def write(path, lines):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fp:
        fp.write("\n".join(lines) + "\n")


def block(start, count):
    return ["<posx>{0}</posx>".format(i) for i in range(start, start + count)]


class CopiedLinesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.root = self.mktemp()

    def test_a_run_from_the_base_file_of_the_same_name_counts(self):
        write(os.path.join(self.root, "script-plex-a.xml.tpl"), ["<base/>"] + block(0, 12) + ["</base>"])
        write(os.path.join(self.root, "themes", "t", "script-plex-a.xml.tpl"), ["<theme/>"] + block(0, 12))
        self.assertEqual(copied_lines(self.root), {"t/script-plex-a.xml.tpl": (12, 0)})

    def test_a_block_two_theme_files_share_counts_in_both(self):
        write(os.path.join(self.root, "themes", "t", "script-plex-a.xml.tpl"), block(0, 11) + ["<a/>"])
        write(os.path.join(self.root, "themes", "t", "includes", "b.xml.tpl"), ["<b/>"] + block(0, 11))
        self.assertEqual(copied_lines(self.root), {"t/script-plex-a.xml.tpl": (0, 11),
                                                   "t/includes/b.xml.tpl": (0, 11)})

    def test_indentation_and_blank_lines_do_not_hide_a_copy(self):
        write(os.path.join(self.root, "script-plex-a.xml.tpl"), block(0, 10))
        spaced = []
        for line in block(0, 10):
            spaced += ["        " + line + "  ", ""]
        write(os.path.join(self.root, "themes", "t", "script-plex-a.xml.tpl"), spaced)
        self.assertEqual(copied_lines(self.root), {"t/script-plex-a.xml.tpl": (10, 0)})

    def test_shorter_runs_and_other_windows_do_not_count(self):
        write(os.path.join(self.root, "script-plex-a.xml.tpl"), block(0, 9))
        write(os.path.join(self.root, "script-plex-b.xml.tpl"), block(100, 12))
        write(os.path.join(self.root, "themes", "t", "script-plex-a.xml.tpl"), block(0, 9) + block(100, 12))
        self.assertEqual(copied_lines(self.root), {})

    def test_repeats_inside_one_file_do_not_count(self):
        write(os.path.join(self.root, "themes", "t", "script-plex-a.xml.tpl"), block(0, 10) + block(0, 10))
        self.assertEqual(copied_lines(self.root), {})


class ShippedThemeCopiesTest(KodiTestCase):
    def test_theme_files_copy_no_more_lines_than_allowed(self):
        copies = copied_lines(TEMPLATE_DIR)
        for name in sorted(set(copies) | set(ALLOWED)):
            found, allowed = copies.get(name, (0, 0)), ALLOWED.get(name, (0, 0))
            with self.subTest(file=name):
                self.assertLessEqual(found[0], allowed[0], "{0} repeats {1} lines of the base file it replaces "
                                     "(allowed {2}): share them instead".format(name, found[0], allowed[0]))
                self.assertLessEqual(found[1], allowed[1], "{0} repeats {1} lines of other theme files "
                                     "(allowed {2}): share them instead".format(name, found[1], allowed[1]))
                self.assertEqual(found, allowed, "{0} copies fewer lines now: set ALLOWED[{0!r}] to {1}".format(
                    name, found if any(found) else "nothing (remove the entry)"))
