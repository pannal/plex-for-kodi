"""
The watchlist screens' AVAILABILITY row (includes/wl_availability.xml.tpl) has a line of its own.

A watchlist film (script-plex-pre_play-wl) and a watchlist show (script-plex-seasons) under the Modern (2027) theme
show where the item is available, or its release date, in that row. It must not be drawn over the title, the meta
row, the ratings, the summary or the button row, in any of the positions their conditional slides move them to.
"""

import copy
import re
import tempfile
import unittest
from xml.etree import ElementTree as ET

from tests.base import make_engine

AVAILABILITY = "Window.Property(wl_server_availability_verbose)"


def hidden_with_availability(control):
    """Shown only while there's no availability text: never on screen together with the row."""
    visible = control.findtext("visible") or ""
    return re.search(r"(?<!!)String\.IsEmpty\(" + re.escape(AVAILABILITY) + r"\)", visible) is not None


def number(text):
    return int(float(text)) if text not in (None, "", "auto") else 0


def slides(control):
    """The vertical moves of the control's Conditional slide animations."""
    moves = []
    for anim in control.findall("animation"):
        if anim.text and anim.text.strip() == "Conditional" and anim.get("effect") == "slide":
            moves.append(number(anim.get("end", "0,0").split(",")[1]))
        if anim.get("type") == "Conditional":
            for effect in anim.findall("effect"):
                if effect.get("type") == "slide":
                    moves.append(number(effect.get("end", "0,0").split(",")[1]))
    return moves


class Layout(object):
    def __init__(self, xml):
        self.root = ET.fromstring(xml)
        self.parent = {child: node for node in self.root.iter() for child in node}

    def chain(self, control):
        """The control's control ancestors, outermost first, and the control itself."""
        nodes = []
        node = control
        while node is not None and node is not self.root:
            if node.tag == "control":
                nodes.append(node)
            node = self.parent.get(node)
        return list(reversed(nodes))

    def span(self, a, b):
        """a's top and bottom against b's common ancestor: (lowest top, highest bottom) over the slides below it."""
        ca, cb = self.chain(a), self.chain(b)
        shared = 0
        while shared < min(len(ca), len(cb)) and ca[shared] is cb[shared]:
            shared += 1
        own = ca[shared:]
        for node in own[:-1]:
            self.assertNotLaidOut(node)
        top = sum(number(n.findtext("posy")) for n in own)
        moves = [m for n in own for m in slides(n)]
        bottom = top + number(a.findtext("height"))
        return top + sum(m for m in moves if m < 0), bottom + sum(m for m in moves if m > 0)

    @staticmethod
    def assertNotLaidOut(node):
        # a grouplist places its children itself: their posy says nothing about where they are
        assert node.get("type") != "grouplist", "can't place a control inside a grouplist"


class WatchlistAvailabilityLayoutTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data

        engine = make_engine(tempfile.mkdtemp(prefix="um4k-wl-availability-"))
        data = prepare_template_data("modern-2027", copy.deepcopy(TEMPLATE_CONTEXTS))
        engine.prepare_loader([engine.custom_template_dir, engine.theme_dir("modern-2027"), engine.template_dir])
        cls.windows = {
            name: Layout(engine.compile("script-plex-{0}.xml.tpl".format(name), data))
            for name in ("pre_play-wl", "seasons")
        }

    @staticmethod
    def neighbours(layout):
        """The controls the row shares the screen with: title or logo, meta row, ratings, summary, button row."""
        root = layout.root
        found = {}
        for c in root.iter("control"):
            label, texture = c.findtext("label") or "", c.findtext("texture") or ""
            if c.get("type") == "label" and label == "$INFO[Window.Property(title)]":
                found.setdefault("title", []).append(c)
            elif c.get("type") == "image" and "Window.Property(clear.logo)" in texture:
                found.setdefault("clear logo", []).append(c)
            elif c.get("type") == "textbox" and "Window.Property(summary)" in label:
                found.setdefault("summary", []).append(c)
            elif c.get("type") == "grouplist" and c.get("id") == "7850":
                found.setdefault("ratings", []).append(c)
            elif c.get("type") == "grouplist" and c.get("id") == "300":
                found.setdefault("buttons", []).append(c)
            elif (
                c.get("type") == "grouplist"
                and c.findtext("posy") is not None
                and any("Window.Property(genres.short)" in (lbl.findtext("label") or "") for lbl in c.iter("control"))
            ):
                found.setdefault("meta row", []).append(c)
        return found

    def availability_row(self, layout):
        rows = [
            c
            for c in layout.root.iter("control")
            if c.get("type") == "grouplist" and AVAILABILITY in (c.findtext("visible") or "")
        ]
        self.assertEqual(len(rows), 1)
        return rows[0]

    def test_the_row_is_drawn_over_nothing(self):
        for name, layout in self.windows.items():
            row = self.availability_row(layout)
            neighbours = self.neighbours(layout)
            self.assertEqual(set(neighbours), {"title", "clear logo", "summary", "ratings", "buttons", "meta row"})
            for what, controls in neighbours.items():
                for control in controls:
                    if hidden_with_availability(control):
                        continue
                    with self.subTest(window=name, under=what):
                        top, bottom = layout.span(row, control)
                        other_top, other_bottom = layout.span(control, row)
                        self.assertTrue(
                            bottom <= other_top or top >= other_bottom,
                            "AVAILABILITY {0}-{1} overlaps the {2} {3}-{4}".format(
                                top, bottom, what, other_top, other_bottom
                            ),
                        )

    def test_the_row_starts_in_the_content_column(self):
        for name, layout in self.windows.items():
            row = self.availability_row(layout)
            summary = self.neighbours(layout)["summary"][0]
            with self.subTest(window=name):
                left = sum(number(n.findtext("posx")) for n in layout.chain(row))
                self.assertEqual(left, sum(number(n.findtext("posx")) for n in layout.chain(summary)))

    def test_a_show_without_availability_keeps_its_three_line_summary(self):
        layout = self.windows["seasons"]
        boxes = self.neighbours(layout)["summary"]
        plain = [c for c in boxes if not (AVAILABILITY in (c.findtext("visible") or "")) or hidden_with_availability(c)]
        self.assertEqual([c.findtext("height") for c in plain], ["90"])


if __name__ == "__main__":
    unittest.main()
