"""
Compiled-XML and static guardrails for the Modern (2027) theme.

Three checks keep Modern (2027) consistent across Wave 0 and Wave 1:
  - Rule A (Frame-0 flash guard): Floating dialog frame groups repositioned at
    runtime must stay hidden until initialized (or shown after positioning).
  - Rule B (Legacy chrome banlist): Hardcoded legacy fills must not creep into
    compiled Modern (2027) XML; existing occurrences live in a shrinking
    allowlist that Wave 1 empties to {}.
  - Rule C (Palette static audit): Modern (2027) dialog classes must apply the
    menu_colors palette in onFirstInit().

Each rule carries a companion ratchet test that fails when a recorded exemption
is fixed, so Wave 0/Wave 1 PRs cannot leave stale allowlist entries behind.
"""

import ast
import os
import shutil
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from typing import ClassVar

from . import REPO_ROOT
from .base import KodiTestCase, make_engine

LEGACY_CHROME_BANLIST = frozenset(
    {
        "F2111111",
        "4D000000",
        "E60A0F0D",
        "FF414141",
        "99111111",
        "40000000",
        "33FFFFFF",
        "4DFFFFFF",
    }
)

FILL_TEXTURE_TAGS = frozenset(
    {
        "texture",
        "texturefocus",
        "texturenofocus",
        "alttexturefocus",
        "alttexturenofocus",
        "texturesliderbackground",
        "texturesliderbar",
        "texturesliderbarfocus",
        "textureslidernib",
        "textureslidernibfocus",
        "texturebg",
        "midtexture",
    }
)

BOUNDARY_CHEVRON_TEXTURES = frozenset(
    {
        "script.plex/indicators/chevron-white.png",
        "script.plex/indicators/chevron-white-l.png",
    }
)

# Floating dialog templates whose frame group (id="200") is repositioned in
# Python before display, plus menu.xml.tpl dropdowns (group id="100").
# Every Modern (2027) floating dialog matching these names is audited.
FLOATING_DIALOG_NAME_TOKENS = ("dialog", "dropdown", "menu", "picker", "card_list")

# All Modern (2027) floating dialog templates carry a frame-0 initialized guard.
KNOWN_MISSING_FRAME0_GUARD: frozenset[str] = frozenset()

# All compiled Modern (2027) XML templates are free of legacy hardcoded fills.
LEGACY_CHROME_ALLOWLIST: dict[str, dict[str, int]] = {}

# Modern (2027) dialog classes required to call menu_colors.apply_palette()
# in onFirstInit(): class_name -> relative path under REPO_ROOT.
AUDITED_DIALOG_CLASSES = {
    "SelectDialog": os.path.join("lib", "windows", "dialog.py"),
    "VideoSettingsDialog": os.path.join("lib", "windows", "playersettings.py"),
    "DropdownDialog": os.path.join("lib", "windows", "dropdown.py"),
    "MediaDetailsDialog": os.path.join("lib", "windows", "info.py"),
    "SummaryDialog": os.path.join("lib", "windows", "info.py"),
    "InfoWindow": os.path.join("lib", "windows", "info.py"),
    "OptionsDialog": os.path.join("lib", "windows", "optionsdialog.py"),
    "PlaylistDialog": os.path.join("lib", "windows", "seekdialog.py"),
}

# All audited Modern (2027) dialogs now apply menu_colors.apply_palette() in onFirstInit().
KNOWN_MISSING_PALETTE_DIALOGS: frozenset[str] = frozenset()


def compile_modern2027_templates():
    """Compile every Modern (2027) window template (base + theme-only) into XML trees."""
    tmp_dir = tempfile.mkdtemp(prefix="pm4k-m2027-")
    try:
        engine = make_engine(tmp_dir)
        engine.apply("modern-2027", lambda at, steps, msg: None)
        trees: dict[str, ET.Element] = {}
        for name in engine.templates_for("modern-2027"):
            path = os.path.join(tmp_dir, f"script-plex-{name}.xml")
            with open(path, "r", encoding="utf-8") as fp:
                trees[name] = ET.fromstring(fp.read())
        return trees
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def find_floating_frame_groups(root):
    """Return list of (group_id, visible_text) for floating dialog frame groups."""
    found: list[tuple[str, str]] = []
    controls = root.find("controls")
    if controls is None:
        return found
    for ctrl in controls.findall("control"):
        if ctrl.get("type") != "group":
            continue
        gid = ctrl.get("id")
        if gid in ("100", "200"):
            found.append((gid, (ctrl.findtext("visible") or "").strip()))
    return found


def _tokenize_kodi_bool(expr: str) -> list[str]:
    """Split a Kodi boolean condition into operators (!, +, |, [, ]) and atoms."""
    tokens: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in expr:
        if ch == "(":
            depth += 1
            buf.append(ch)
        elif ch == ")":
            depth = max(0, depth - 1)
            buf.append(ch)
        elif depth == 0 and ch in "!+|[]":
            atom = "".join(buf).strip()
            if atom:
                tokens.append(atom)
            buf = []
            tokens.append(ch)
        else:
            buf.append(ch)
    atom = "".join(buf).strip()
    if atom:
        tokens.append(atom)
    return tokens


def _eval_kodi_bool_when_uninitialized(
    expr: str, uninitialized_true_atoms: frozenset[str]
) -> bool | None:
    """
    Evaluate a Kodi boolean visibility expression on frame 0 (before the dialog
    is initialized/shown) using Kleene 3-valued logic:
      - Atoms in `uninitialized_true_atoms` (e.g. String.IsEmpty(Window.Property(initialized)))
        evaluate to True.
      - All other atoms evaluate to None (unknown: could be True or False on frame 0).
    Returns False iff the expression is guaranteed False on every branch on frame 0.
    """
    tokens = _tokenize_kodi_bool(expr)
    if not tokens:
        return None
    pos = 0

    def parse_or() -> bool | None:
        nonlocal pos
        val = parse_and()
        while pos < len(tokens) and tokens[pos] == "|":
            pos += 1
            rhs = parse_and()
            if val is True or rhs is True:
                val = True
            elif val is False and rhs is False:
                val = False
            else:
                val = None
        return val

    def parse_and() -> bool | None:
        nonlocal pos
        val = parse_unary()
        while pos < len(tokens) and tokens[pos] == "+":
            pos += 1
            rhs = parse_unary()
            if val is False or rhs is False:
                val = False
            elif val is True and rhs is True:
                val = True
            else:
                val = None
        return val

    def parse_unary() -> bool | None:
        nonlocal pos
        if pos >= len(tokens):
            return None
        tok = tokens[pos]
        if tok == "!":
            pos += 1
            sub = parse_unary()
            return None if sub is None else (not sub)
        if tok == "[":
            pos += 1
            sub = parse_or()
            if pos >= len(tokens) or tokens[pos] != "]":
                return None
            pos += 1
            return sub
        pos += 1
        return True if tok.lower() in uninitialized_true_atoms else None

    result = parse_or()
    if pos != len(tokens):
        return None
    return result


def has_frame0_guard(group_id, visible_expr):
    """True iff every visibility path hides the frame group until positioned/initialized."""
    if not visible_expr:
        return False
    guarded_atoms = {"string.isempty(window.property(initialized))"}
    if group_id == "100":
        # menu.xml.tpl dropdowns (group 100) position the group then set Window.Property(show).
        guarded_atoms.add("string.isempty(window.property(show))")
    return (
        _eval_kodi_bool_when_uninitialized(visible_expr, frozenset(guarded_atoms))
        is False
    )


def _is_intentional_row_scroll_scrim(control):
    """True for default_background.xml.tpl's full-canvas row-scroll dim scrim."""
    if control.get("type") != "image":
        return False
    tex = (control.findtext("texture") or "").strip()
    cd = (control.findtext("colordiffuse") or "").strip().upper()
    if tex != "script.plex/white-square.png" or cd != "4D000000":
        return False
    for anim in control.findall("animation"):
        if (
            (anim.text or "").strip() == "VisibleChange"
            and anim.get("effect") == "fade"
            and anim.get("time") == "600"
        ):
            return True
    return False


def find_legacy_chrome_fills(root):
    """Return {HEX: count} of legacy hardcoded fills in an XML element tree."""
    ignored_colordiffuse_ids = set()
    for ctrl in root.iter("control"):
        if _is_intentional_row_scroll_scrim(ctrl):
            cd_el = ctrl.find("colordiffuse")
            if cd_el is not None:
                ignored_colordiffuse_ids.add(id(cd_el))

    counts: Counter[str] = Counter()
    for el in root.iter():
        if el.tag == "colordiffuse":
            if id(el) in ignored_colordiffuse_ids:
                continue
            val = (el.text or "").strip().upper()
            if val in LEGACY_CHROME_BANLIST:
                counts[val] += 1
        elif el.tag in FILL_TEXTURE_TAGS:
            val = (el.get("colordiffuse") or "").strip().upper()
            if val not in LEGACY_CHROME_BANLIST:
                continue
            tex = (el.text or "").strip()
            if val == "40000000" and tex in BOUNDARY_CHEVRON_TEXTURES:
                continue
            counts[val] += 1
    return dict(sorted(counts.items()))


def _body_calls_apply_palette(func_node):
    """True if AST function node directly calls menu_colors.apply_palette(...)."""
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and func.attr == "apply_palette"
            and isinstance(func.value, ast.Name)
            and func.value.id == "menu_colors"
        ):
            return True
    return False


def _self_helper_calls(func_node):
    """Yield method names invoked as self.<name>(...) inside func_node."""
    for node in ast.walk(func_node):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "self"
        ):
            yield func.attr


def class_applies_palette_in_on_first_init(source_text, class_name):
    """
    Parse Python source and check whether class_name.onFirstInit() invokes
    menu_colors.apply_palette(...) directly or via a helper method on the class.
    """
    tree = ast.parse(source_text)
    class_node = None
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            class_node = node
            break
    if class_node is None:
        raise AssertionError(f"class {class_name} not found")

    methods = {
        stmt.name: stmt for stmt in class_node.body if isinstance(stmt, ast.FunctionDef)
    }
    on_first_init = methods.get("onFirstInit")
    if on_first_init is None:
        return False
    if _body_calls_apply_palette(on_first_init):
        return True
    for helper_name in _self_helper_calls(on_first_init):
        helper = methods.get(helper_name)
        if helper is not None and _body_calls_apply_palette(helper):
            return True
    return False


class _Modern2027CompiledBase(KodiTestCase):
    """Shared compiled Modern (2027) XML trees so compilation runs once per class."""

    trees: ClassVar[dict[str, ET.Element]] = {}

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.trees = compile_modern2027_templates()


class Modern2027FrameZeroGuardTest(_Modern2027CompiledBase):
    """Rule A: Floating dialog frame groups stay hidden until positioned/initialized."""

    def _unguarded_floating_dialogs(self):
        unguarded = {}
        checked = 0
        for name, root in sorted(self.trees.items()):
            if not any(tok in name for tok in FLOATING_DIALOG_NAME_TOKENS):
                continue
            for gid, vis in find_floating_frame_groups(root):
                checked += 1
                if not has_frame0_guard(gid, vis):
                    unguarded[name] = f"group id={gid} visible={vis!r}"
        return unguarded, checked

    def test_floating_dialog_frames_gate_visibility_until_initialized(self):
        unguarded, checked = self._unguarded_floating_dialogs()
        self.assertGreaterEqual(
            checked, 9, "expected floating dialog templates to be audited"
        )
        unexpected = {
            name: detail
            for name, detail in unguarded.items()
            if name not in KNOWN_MISSING_FRAME0_GUARD
        }
        self.assertEqual(
            {},
            unexpected,
            "Modern (2027) floating dialog frame groups missing frame-0 initialized guard",
        )

    def test_missing_frame0_guard_list_is_not_stale(self):
        unguarded, _ = self._unguarded_floating_dialogs()
        fixed = sorted(KNOWN_MISSING_FRAME0_GUARD - set(unguarded))
        self.assertEqual(
            [],
            fixed,
            "these templates now have a frame-0 guard - remove them from KNOWN_MISSING_FRAME0_GUARD",
        )

    def test_frame0_guard_helper_catches_missing_gate(self):
        bad_xml = ET.fromstring(
            "<window><controls>"
            '<control type="group" id="200"><visible>!Window.IsVisible(sliderdialog)</visible></control>'
            "</controls></window>"
        )
        groups = find_floating_frame_groups(bad_xml)
        self.assertEqual(1, len(groups))
        self.assertFalse(has_frame0_guard(*groups[0]))

        good_xml = ET.fromstring(
            "<window><controls>"
            '<control type="group" id="200">'
            "<visible>!String.IsEmpty(Window.Property(initialized)) + !Window.IsVisible(sliderdialog)</visible>"
            "</control>"
            "</controls></window>"
        )
        good_groups = find_floating_frame_groups(good_xml)
        self.assertTrue(has_frame0_guard(*good_groups[0]))

        # Every OR branch must stay gated; an unguarded OR branch allows frame-0 visibility.
        self.assertFalse(
            has_frame0_guard(
                "200",
                "!String.IsEmpty(Window.Property(initialized)) | !Window.IsVisible(sliderdialog)",
            )
        )
        self.assertFalse(
            has_frame0_guard(
                "100",
                "!String.IsEmpty(Window.Property(show)) | !Window.IsVisible(sliderdialog)",
            )
        )
        self.assertFalse(
            has_frame0_guard(
                "200",
                "[!String.IsEmpty(Window.Property(initialized)) + !Window.IsVisible(sliderdialog)] | !Window.IsVisible(busydialog)",
            )
        )
        self.assertTrue(
            has_frame0_guard(
                "200",
                "[!String.IsEmpty(Window.Property(initialized)) + !Window.IsVisible(sliderdialog)] | [!String.IsEmpty(Window.Property(initialized)) + !Window.IsVisible(busydialog)]",
            )
        )
        self.assertTrue(
            has_frame0_guard(
                "100",
                "!String.IsEmpty(Window.Property(show)) + !Window.IsVisible(sliderdialog)",
            )
        )

    def test_settings_picker_side_cards_and_floating_dialogs_fade_smoothly_on_visible(
        self,
    ):
        picker = self.trees["settings_picker"]
        for gid in ("300", "310"):
            grp = picker.find(f".//control[@id='{gid}']")
            self.assertIsNotNone(grp, gid)
            self.assertIn(
                "!String.IsEmpty(Window.Property(initialized))",
                grp.findtext("visible") or "",
                gid,
            )

        for name, gid in (
            ("settings_select_dialog", "200"),
            ("video_settings_dialog", "200"),
            ("dropdown", "100"),
            ("options_dialog", "200"),
        ):
            grp = self.trees[name].find(f".//control[@id='{gid}']")
            self.assertIsNotNone(grp, name)
            vis_fades = [
                a
                for a in grp.findall("animation")
                if (a.text or "").strip() == "Visible" and a.get("effect") == "fade"
            ]
            self.assertTrue(vis_fades, f"{name} group {gid} missing Visible fade-in")


class Modern2027LegacyChromeBanlistTest(_Modern2027CompiledBase):
    """Rule B: No new/unlisted legacy hardcoded fills in compiled Modern (2027) XML."""

    def _current_legacy_fills(self):
        found = {}
        for name, root in sorted(self.trees.items()):
            hits = find_legacy_chrome_fills(root)
            if hits:
                found[name] = hits
        return found

    def test_no_new_or_unlisted_legacy_chrome_fills(self):
        current = self._current_legacy_fills()
        regressions: dict[str, dict[str, str]] = {}
        for name, hits in sorted(current.items()):
            allowed = LEGACY_CHROME_ALLOWLIST.get(name, {})
            for color, count in sorted(hits.items()):
                allowed_count = allowed.get(color, 0)
                if count > allowed_count:
                    regressions.setdefault(name, {})[
                        color
                    ] = f"{count} (allowed {allowed_count})"
        self.assertEqual(
            {},
            regressions,
            "new or increased legacy hardcoded fills in compiled Modern (2027) XML",
        )

    def test_legacy_chrome_allowlist_is_not_stale(self):
        current = self._current_legacy_fills()
        stale: dict[str, dict[str, str]] = {}
        for name, allowed in sorted(LEGACY_CHROME_ALLOWLIST.items()):
            actual = current.get(name, {})
            for color, allowed_count in sorted(allowed.items()):
                actual_count = actual.get(color, 0)
                if actual_count < allowed_count:
                    stale.setdefault(name, {})[
                        color
                    ] = f"{actual_count} (allowlist has {allowed_count})"
        self.assertEqual(
            {},
            stale,
            "legacy chrome was cleaned up - shrink or remove these entries from LEGACY_CHROME_ALLOWLIST",
        )

    def test_banlist_helper_catches_legacy_fills_and_allows_scrims(self):
        sample = ET.fromstring(
            "<window><controls>"
            "<!-- comments mentioning F2111111 or 4DFFFFFF are ignored -->"
            '<control type="image">'
            "<visible>!String.IsEmpty(Window.Property(row.focused))</visible>"
            '<animation effect="fade" start="0" end="100" time="600" reversible="true">VisibleChange</animation>'
            "<texture>script.plex/white-square.png</texture>"
            "<colordiffuse>4D000000</colordiffuse>"
            "</control>"
            '<control type="image">'
            '<texture colordiffuse="40000000">script.plex/indicators/chevron-white.png</texture>'
            "</control>"
            '<control type="label"><textcolor>33FFFFFF</textcolor></control>'
            '<control type="image"><texture colordiffuse="F2111111">script.plex/white-square-rounded.png</texture></control>'
            '<control type="button"><texturefocus colordiffuse="4DFFFFFF">script.plex/white-square-rounded.png</texturefocus></control>'
            '<control type="scrollbar">'
            '<texturesliderbar colordiffuse="33FFFFFF">script.plex/white-square-rounded.png</texturesliderbar>'
            '<texturesliderbarfocus colordiffuse="FF414141">script.plex/white-square-rounded.png</texturesliderbarfocus>'
            "</control>"
            '<control type="progress"><midtexture colordiffuse="E60A0F0D">script.plex/white-square.png</midtexture></control>'
            "</controls></window>"
        )
        self.assertEqual(
            {
                "33FFFFFF": 1,
                "4DFFFFFF": 1,
                "E60A0F0D": 1,
                "F2111111": 1,
                "FF414141": 1,
            },
            find_legacy_chrome_fills(sample),
        )

    def test_preplay_chrome_uses_unified_menu_palette_tokens(self):
        action_row_screens = ("pre_play", "pre_play-wl", "episodes", "seasons")
        badge_screens = ("pre_play", "pre_play-wl", "episodes", "seasons", "home")

        for name in action_row_screens:
            xml = ET.tostring(self.trees[name], encoding="unicode")
            self.assertIn("$INFO[Window(10000).Property(script.plex.menu.trigger)]", xml, name)
            self.assertIn("$INFO[Window(10000).Property(script.plex.menu.trigger_border)]", xml, name)

        for name in badge_screens:
            xml = ET.tostring(self.trees[name], encoding="unicode")
            self.assertIn("$INFO[Window(10000).Property(script.plex.menu.chip)]", xml, name)
            self.assertIn("$INFO[Window(10000).Property(script.plex.menu.border)]", xml, name)
            self.assertIn("$INFO[Window(10000).Property(script.plex.menu.focus)]", xml, name)
            self.assertIn("$INFO[Window(10000).Property(script.plex.menu.accent_focus)]", xml, name)
            self.assertNotIn("E60A0F0D", xml, name)

    def test_remaining_time_pill_uses_readable_chip_with_clock_icon(self):
        for name in ("pre_play", "episodes", "home"):
            root = self.trees[name]
            rem_groups = [
                ctrl
                for ctrl in root.iter("control")
                if ctrl.attrib.get("type") == "grouplist"
                and "remainingTime" in (ctrl.findtext("visible") or "")
            ]
            self.assertTrue(rem_groups, f"{name} missing remainingTime pill grouplist")
            for grp in rem_groups:
                xml = ET.tostring(grp, encoding="unicode")
                self.assertIn("menu.chip", xml, name)
                self.assertNotIn("menu.focus", xml, name)
                self.assertNotIn("menu.accent_focus", xml, name)
                self.assertIn("script.plex/media_info_pills/clock.png", xml, name)

    def test_narrow_group_auto_width_buttons_declare_min_and_max(self):
        """Auto-width buttons inside narrow <group> wrappers must set min/max.

        Without an explicit max attribute, Kodi clamps <width>auto</width> on a
        button to its parent <group>'s width (e.g. 20px), collapsing pill badges.
        """
        broken = []
        for name, root in sorted(self.trees.items()):
            parent_map = {child: parent for parent in root.iter() for child in parent}
            for ctrl in root.iter("control"):
                if ctrl.attrib.get("type") != "button":
                    continue
                width_el = ctrl.find("width")
                if width_el is None or (width_el.text or "").strip() != "auto":
                    continue
                parent = parent_map.get(ctrl)
                if parent is None or parent.attrib.get("type") != "group":
                    continue
                parent_width = (parent.findtext("width") or "").strip()
                if not parent_width.isdigit() or int(parent_width) >= 100:
                    continue
                if "min" not in width_el.attrib or "max" not in width_el.attrib:
                    broken.append((name, parent_width, ctrl.findtext("label", "")))
        self.assertEqual([], broken)


class Modern2027PaletteAuditTest(KodiTestCase):
    """Rule C: Modern (2027) dialog classes call menu_colors.apply_palette() in onFirstInit()."""

    def _audit_dialogs(self):
        missing = set()
        for class_name, rel_path in sorted(AUDITED_DIALOG_CLASSES.items()):
            full_path = os.path.join(REPO_ROOT, rel_path)
            with open(full_path, "r", encoding="utf-8") as fp:
                source = fp.read()
            if not class_applies_palette_in_on_first_init(source, class_name):
                missing.add(class_name)
        return missing

    def test_modern2027_dialogs_apply_menu_palette_in_on_first_init(self):
        missing = self._audit_dialogs()
        unexpected = sorted(missing - KNOWN_MISSING_PALETTE_DIALOGS)
        self.assertEqual(
            [],
            unexpected,
            "Modern (2027) dialog classes missing menu_colors.apply_palette() in onFirstInit()",
        )

    def test_missing_palette_dialog_list_is_not_stale(self):
        missing = self._audit_dialogs()
        fixed = sorted(KNOWN_MISSING_PALETTE_DIALOGS - missing)
        self.assertEqual(
            [],
            fixed,
            "these dialog classes now call menu_colors.apply_palette() - remove from KNOWN_MISSING_PALETTE_DIALOGS",
        )

    def test_palette_audit_helper_catches_missing_call(self):
        missing_src = "class DummyDialog:\n    def onFirstInit(self):\n        self.setFocusId(100)\n"
        self.assertFalse(
            class_applies_palette_in_on_first_init(missing_src, "DummyDialog")
        )

        direct_src = (
            "class DummyDialog:\n"
            "    def onFirstInit(self):\n"
            "        menu_colors.apply_palette(self, neutral=False)\n"
        )
        self.assertTrue(
            class_applies_palette_in_on_first_init(direct_src, "DummyDialog")
        )

        helper_src = (
            "class DummyDialog:\n"
            "    def applyMenuPalette(self):\n"
            "        menu_colors.apply_palette(self, neutral=True)\n"
            "    def onFirstInit(self):\n"
            "        self.applyMenuPalette()\n"
        )
        self.assertTrue(
            class_applies_palette_in_on_first_init(helper_src, "DummyDialog")
        )

    def test_dialogs_preseed_menu_palette_before_show_to_prevent_white_flash(self):
        """BaseDialog/SelectDialog/VideoSettingsDialog must populate menu.* in __init__ before doModal()."""
        from unittest import mock

        from lib import menu_colors
        from lib.windows import dialog, info, kodigui, optionsdialog

        with mock.patch.object(
            kodigui, "themeShipsTemplates", return_value=True
        ), mock.patch.object(
            kodigui,
            "activePanelColors",
            return_value=("#1c3b5a", "#1c3b5a", "#12243a", "#12243a"),
        ):
            fi = info.MediaDetailsDialog(
                "script-plex-media_details_dialog.xml", "", "Main", "1080i"
            )
            self.assertTrue(fi.getProperty("menu.surface").startswith("F5"))
            self.assertTrue(fi.getProperty("menu.chip").startswith("CC"))
            self.assertNotEqual(
                fi.getProperty("menu.surface"),
                menu_colors.NEUTRAL_PALETTE["menu.surface"],
            )

            opt = optionsdialog.OptionsDialog(
                "script-plex-options_dialog.xml", "", "Main", "1080i"
            )
            self.assertTrue(opt.getProperty("menu.surface").startswith("F5"))

            osd_sel = dialog.SelectDialog(
                "script-plex-settings_select_dialog.xml",
                "",
                "Main",
                "1080i",
                non_playback=False,
            )
            self.assertEqual(
                osd_sel.getProperty("menu.surface"),
                menu_colors.NEUTRAL_PALETTE["menu.surface"],
            )

            browse_sel = dialog.SelectDialog(
                "script-plex-settings_select_dialog.xml",
                "",
                "Main",
                "1080i",
                non_playback=True,
            )
            self.assertNotEqual(
                browse_sel.getProperty("menu.surface"),
                menu_colors.NEUTRAL_PALETTE["menu.surface"],
            )
