"""
Kodi takes a mouse click on a scrollbar only on its texture: GUIScrollBarControl::OnMouseEvent moves the bar to a
click only when the background texture's own rectangle holds the point, whatever the control's hitrect (the
hitrect serves drags and the wheel). A Modern (2027) scrollbar is a thin bar, so the theme draws it on a strip as
wide as the area it answers to: the control spans the strip, and its images are transparent except for the bar,
which their fixed left border keeps at its inset and width. The strip takes every click on it, so it stops where
the lists beside it draw (the library grids' letter scrubber, a playlist's rows).
"""

import os
import tempfile
import xml.etree.ElementTree as ET

from PIL import Image

from .base import REPO_ROOT, KodiTestCase, make_engine

MEDIA = os.path.join(REPO_ROOT, "resources", "skins", "Main", "media")
SLIDER_TEXTURES = ("texturesliderbackground", "texturesliderbar", "texturesliderbarfocus")


def number(control, *tags):
    for tag in tags:
        try:
            return float(control.findtext(tag))
        except (TypeError, ValueError):
            continue
    return 0.0


def placed_controls(parent, x=0.0, y=0.0):
    """(control, left, top) on the window for every control under parent, through the groups' offsets."""
    for control in parent.findall("control"):
        left, top = x + number(control, "left", "posx"), y + number(control, "top", "posy")
        yield control, left, top
        if control.get("type") == "group":
            yield from placed_controls(control, left, top)


def drawn_width(control):
    """How wide a list draws its rows: its widest layout, inside the control's own width."""
    widest = 0.0
    for layout in ("itemlayout", "focusedlayout"):
        rows = control.find(layout)
        for part, left, _ in placed_controls(rows if rows is not None else ET.Element(layout)):
            widest = max(widest, left + number(part, "width"))
    return min(widest, number(control, "width"))


def theme_scrollbars(theme):
    """(window, scrollbar control, the window's lists and panels with their places) for every scrollbar in the
    windows the theme ships."""
    engine = make_engine(tempfile.mkdtemp(prefix="um4k-scrollbars-"))
    engine.apply(theme, lambda at, steps, message: None)
    shipped = set()
    for folder in engine.theme_dirs(theme):
        shipped.update(engine.templates_in(folder))
    for name in sorted(shipped):
        window = ET.parse(os.path.join(engine.target_dir, "script-plex-{0}.xml".format(name))).getroot()
        placed = list(placed_controls(window.find("controls")))
        lists = [entry for entry in placed if entry[0].get("type") in ("list", "panel", "fixedlist", "wraplist")]
        for control, left, top in placed:
            if control.get("type") == "scrollbar":
                yield name, control, (left, top), lists


def drawn_bar(texture, width):
    """Where a slider texture's visible pixels land across a control this wide: (from, to), from its left edge,
    and whether the part Kodi stretches, or the column beside it, has any (the texture filter blends neighbouring
    columns, so either would smear across the strip)."""
    image = Image.open(os.path.join(MEDIA, texture.text)).convert("RGBA")
    alpha = image.getchannel("A")
    columns = [x for x in range(image.width) if any(alpha.getpixel((x, y)) for y in range(image.height))]
    border = [int(v) for v in texture.get("border", "0").split(",")]
    left, right = (border[0], border[2]) if len(border) == 4 else (border[0], border[0])
    padded = len(columns) < image.width
    smears = padded and any(left - 1 <= x < image.width - right for x in columns)

    def place(x):  # Kodi's 9-slice: borders keep their size, the middle stretches to fill the control
        if x <= left:
            return x
        if x >= image.width - right:
            return width - (image.width - x)
        return left + (x - left) * (width - left - right) / (image.width - left - right)

    return place(columns[0]), place(columns[-1] + 1), smears


class ScrollbarClickAreaTest(KodiTestCase):
    def test_theme_scrollbars_take_clicks_on_the_area_they_span(self):
        for theme in ("modern-2027", "modern-2027-compact"):
            wide = 0
            for name, control, (left, top), lists in theme_scrollbars(theme):
                with self.subTest(theme=theme, window=name, scrollbar=control.get("id")):
                    self.assertIsNone(control.find("hitrect"), "clicks miss a hitrect: widen the control instead")
                    width, height = number(control, "width"), number(control, "height")
                    for other, other_left, other_top in lists if width >= 36 else ():
                        beside = other_top < top + height and top < other_top + number(other, "height")
                        if beside and other_left < left + width and left < other_left + drawn_width(other):
                            self.fail("the strip takes clicks off list {0}'s rows".format(other.get("id")))
                    wide += width >= 36
                    for tag in SLIDER_TEXTURES:
                        texture = control.find(tag)
                        if texture.text == "-":
                            continue
                        start, end, smears = drawn_bar(texture, width)
                        self.assertIn(end - start, (8, 12), "{0} draws a {1} px bar".format(tag, end - start))
                        self.assertFalse(smears, "{0} smears the bar across the strip".format(tag))
                        self.assertLessEqual(left + end, 1920, "{0}'s bar is off screen".format(tag))
            self.assertGreaterEqual(wide, 12, "{0}: the scrollbars beside lists span their click strips".format(theme))
