"""Tests for Modern (2027) live button anchoring (BUG-02)."""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True

from lib import util
from lib.windows import (
    dialog,
    dropdown,
    episodes,
    kodigui,
    library,
    person,
    playersettings,
    preplay,
    subitems,
    version_menu,
    version_settings,
    version_show,
)
from lib.windows.mixins import subtitledl

from .base import KodiTestCase, Modern2027TestCase


class FakeControl:
    """Minimal Kodi control stub exposing live position, size, and visibility."""

    def __init__(self, x=0, y=0, width=70, height=70, visible=True):
        self._x = x
        self._y = y
        self._width = width
        self._height = height
        self._visible = visible

    def getPosition(self):
        return (self._x, self._y)

    def getX(self):
        return self._x

    def getY(self):
        return self._y

    def getWidth(self):
        return self._width

    def getHeight(self):
        return self._height

    def isVisible(self):
        return self._visible


class FakeWindow:
    def __init__(self, controls):
        self._controls = dict(controls)

    def getControl(self, control_id):
        if control_id not in self._controls:
            raise RuntimeError(f"missing control {control_id}")
        return self._controls[control_id]


class AnchorHelpersTest(KodiTestCase):
    def test_anchor_below_control_tracks_visible_horizontal_grouplist_siblings(self):
        siblings = (304, 302, 305, 307, 326, 303, 308, 325, 306)
        # Compact button set: Info (304), Play (302), Media Settings (325), More (306)
        compact = FakeWindow(
            {
                304: FakeControl(width=70, height=70, visible=True),
                302: FakeControl(width=70, height=70, visible=True),
                305: FakeControl(width=70, height=70, visible=False),
                307: FakeControl(width=70, height=70, visible=False),
                326: FakeControl(width=70, height=70, visible=False),
                303: FakeControl(width=70, height=70, visible=False),
                308: FakeControl(width=70, height=70, visible=False),
                325: FakeControl(width=70, height=70, visible=True),
                306: FakeControl(width=70, height=70, visible=True),
            }
        )
        # Media Settings is 3rd visible (index 2): x = 105 + 140 + inset 8 = 253
        # Pill bottom = 585 + 10 + 51 = 646; + offset_y 8 = 654
        anchor_compact = kodigui.anchorBelowControl(
            compact,
            325,
            origin=(105, 585),
            siblings=siblings,
            default_width=70,
            default_height=51,
            inset_x=8,
            inset_y=10,
            offset_y=8,
        )
        self.assertEqual(anchor_compact, (253, 654, "top-left"))

        # Expanded button set: Info + Resume + Restart + Versions + Trailer + Watchlist before 325 (6 visible)
        expanded = FakeWindow(
            {
                304: FakeControl(width=70, height=70, visible=True),
                302: FakeControl(width=70, height=70, visible=False),
                305: FakeControl(width=70, height=70, visible=True),
                307: FakeControl(width=70, height=70, visible=True),
                326: FakeControl(width=70, height=70, visible=True),
                303: FakeControl(width=70, height=70, visible=True),
                308: FakeControl(width=70, height=70, visible=True),
                325: FakeControl(width=70, height=70, visible=True),
                306: FakeControl(width=70, height=70, visible=True),
            }
        )
        # Media Settings is 7th visible (index 6): x = 105 + 420 + 8 = 533
        anchor_expanded = kodigui.anchorBelowControl(
            expanded,
            325,
            origin=(105, 585),
            siblings=siblings,
            default_width=70,
            default_height=51,
            inset_x=8,
            inset_y=10,
            offset_y=8,
        )
        self.assertEqual(anchor_expanded, (533, 654, "top-left"))

    def test_anchor_above_control_aligns_above_trigger_and_supports_right_align(self):
        win = FakeWindow(
            {
                304: FakeControl(width=70, height=70, visible=True),
                305: FakeControl(width=70, height=70, visible=True),
            }
        )
        # Button 305 at index 1 -> x = 105 + 70 + 8 = 183; top = 924 + 10 = 934; - 8 = 926
        anchor_left = kodigui.anchorAboveControl(
            win,
            305,
            origin=(105, 924),
            siblings=(304, 305),
            default_width=70,
            default_height=51,
            inset_x=8,
            inset_y=10,
            offset_y=8,
            align="bottom-left",
        )
        self.assertEqual(anchor_left, (183, 926, "bottom-left"))

        # Standalone OSD button right-aligned
        osd = FakeWindow(
            {900: FakeControl(x=1818, y=998, width=42, height=42, visible=True)}
        )
        anchor_right = kodigui.anchorAboveControl(
            osd,
            900,
            offset_y=12,
            align="bottom-right",
        )
        self.assertEqual(anchor_right, (1860, 986, "bottom-right"))

    def test_anchor_clamps_out_of_bounds_coordinates_and_falls_back_when_unmounted(
        self,
    ):
        edge = FakeWindow(
            {10: FakeControl(x=2200, y=1300, width=80, height=60, visible=True)}
        )
        ax, ay, align = kodigui.anchorBelowControl(edge, 10, offset_y=8)
        self.assertEqual(align, "top-left")
        self.assertLessEqual(ax, 1920 - 24)
        self.assertLessEqual(ay, 1080 - 24)

        empty = FakeWindow({})
        fallback = (175, 660, "top-left")
        self.assertEqual(
            kodigui.anchorBelowControl(
                empty, 325, origin=(105, 585), siblings=(304, 325), fallback=fallback
            ),
            fallback,
        )

    def test_dialog_reexports_anchor_helpers(self):
        self.assertIs(dialog.anchorBelowControl, kodigui.anchorBelowControl)
        self.assertIs(dialog.anchorAboveControl, kodigui.anchorAboveControl)

    def test_anchor_reads_fresh_native_widths_via_window_proxy_after_resize(self):
        # Simulate Kodi's cached vecControls on the window returning a stale filter width (80),
        # while a fresh xbmcgui.Window(win_id) proxy reads the updated native width (220).
        stale_win = FakeWindow(
            {
                211: FakeControl(width=80, height=65, visible=True),
                210: FakeControl(width=140, height=65, visible=True),
            }
        )
        stale_win._winID = 13042
        live_controls = {
            211: FakeControl(width=220, height=65, visible=True),
            210: FakeControl(width=140, height=65, visible=True),
        }
        with mock.patch.object(
            kodigui.xbmcgui, "Window", side_effect=lambda wid: FakeWindow(live_controls)
        ) as win_ctor:
            anchor = kodigui.anchorBelowControl(
                stale_win,
                210,
                origin=(105, 127),
                siblings=(211, 210),
                default_height=65,
                offset_y=8,
            )
        win_ctor.assert_called_once_with(13042)
        # 105 + 220 (live width, not stale 80) = 325
        self.assertEqual(anchor, (325, 200, "top-left"))


class CallerAnchorWiringTest(Modern2027TestCase, KodiTestCase):
    def test_preplay_settings_options_and_resume_compute_live_anchors(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.video = mock.Mock(
            type="movie",
            viewOffset=mock.Mock(asInt=mock.Mock(return_value=120000)),
            isWatched=False,
            mediaChoice=mock.Mock(),
            server=mock.Mock(allowsMediaDeletion=False),
            getLibrarySectionTitle=mock.Mock(return_value="Movies"),
        )
        win.hasResumeButtons = True
        win.setAudioAndSubtitleInfo = mock.Mock()
        win.getProperty = mock.Mock(return_value="")
        controls = {
            304: FakeControl(width=70, height=70, visible=True),
            302: FakeControl(width=70, height=70, visible=False),
            305: FakeControl(width=70, height=70, visible=True),
            307: FakeControl(width=70, height=70, visible=True),
            326: FakeControl(width=70, height=70, visible=True),
            303: FakeControl(width=70, height=70, visible=False),
            308: FakeControl(width=70, height=70, visible=True),
            309: FakeControl(width=70, height=70, visible=False),
            325: FakeControl(width=70, height=70, visible=True),
            306: FakeControl(width=70, height=70, visible=True),
        }
        win.getControl = lambda cid: controls[cid]

        # 5 visible before 325 (304, 305, 307, 326, 308) -> x = 105 + 350 + 8 = 463
        with mock.patch.object(preplay.playersettings, "showDialog") as shown:
            win.settingsButtonClicked()
        self.assertEqual(
            shown.call_args.kwargs["anchor"], (463, util.vscalei(654), "top-left")
        )

        # 6 visible before 306 (+ 325) -> x = 105 + 420 + 8 = 533
        ENV.settings["cache_requests"] = "[]"
        with mock.patch.object(
            preplay.dropdown, "showDetailMenu", return_value=None
        ) as shown_opts, mock.patch.object(
            preplay.watchtogether, "offers", return_value=False
        ), mock.patch.object(
            preplay.plexapp, "ACCOUNT", SimpleNamespace(isAdmin=False)
        ):
            win.optionsButtonClicked()
        self.assertEqual(
            shown_opts.call_args.kwargs["anchor"], (533, util.vscalei(654), "top-left")
        )

    def test_seasons_show_window_accounts_for_no_clear_logo_vertical_shift(self):
        win = subitems.ShowWindow.__new__(subitems.ShowWindow)
        props = {"clear.logo": "http://logo"}
        win.getProperty = lambda k: props.get(k, "")
        controls = {
            302: FakeControl(width=70, height=70, visible=True),
            326: FakeControl(width=70, height=70, visible=True),
            303: FakeControl(width=70, height=70, visible=True),
            304: FakeControl(width=70, height=70, visible=True),
        }
        win.getControl = lambda cid: controls[cid]

        with_logo = win.actionRowAnchor(304)
        props["clear.logo"] = ""
        without_logo = win.actionRowAnchor(304)
        self.assertEqual(with_logo[0], without_logo[0])
        self.assertEqual(with_logo[1] - without_logo[1], util.vscalei(36))

    def test_episodes_action_row_anchors_above_live_button(self):
        win = episodes.EpisodesWindow.__new__(episodes.EpisodesWindow)
        controls = {
            304: FakeControl(width=70, height=70, visible=True),
            326: FakeControl(width=70, height=70, visible=True),
            301: FakeControl(width=70, height=70, visible=True),
            302: FakeControl(width=70, height=70, visible=True),
            305: FakeControl(width=70, height=70, visible=True),
            303: FakeControl(width=70, height=70, visible=True),
        }
        win.getControl = lambda cid: controls[cid]
        # 4 visible before 305 -> x = 105 + 280 + 8 = 393; above 924 + 10 - 8 = 926
        self.assertEqual(
            win.actionRowAnchor(305), (393, util.vscalei(926), "bottom-left")
        )
        self.assertEqual(
            win.actionRowAnchor(303), (463, util.vscalei(926), "bottom-left")
        )

    def test_show_resume_menu_forwards_anchor(self):
        anchor = (183, 654, "top-left")
        with mock.patch.object(dropdown, "showDetailMenu", return_value=None) as shown:
            dropdown.showResumeMenu(60000, modern=True, pos=(660, 441), anchor=anchor)
        self.assertEqual(shown.call_args.kwargs["anchor"], anchor)

    def test_download_plex_subtitles_and_video_settings_forward_anchor(self):
        anchor = (393, 654, "top-left")
        sub = SimpleNamespace(
            score=mock.Mock(asInt=mock.Mock(return_value=95)),
            hearingImpaired=mock.Mock(asInt=mock.Mock(return_value=0)),
            forced=mock.Mock(asInt=mock.Mock(return_value=0)),
            sourceKey="src1",
            key="k1",
            providerTitle="OpenSubtitles",
            title="English.srt",
        )
        video = mock.Mock(server=mock.Mock(platform="plex"))
        video.findSubtitles = mock.Mock(return_value=[sub])

        host = subtitledl.PlexSubtitleDownloadMixin()
        host.setProperty = mock.Mock()
        host.getProperty = mock.Mock(return_value="")
        with mock.patch.object(
            subtitledl.PlexSubtitleDownloadMixin,
            "get_subtitle_language_tuple",
            return_value=(SimpleNamespace(name="English"), "en", "en"),
        ), mock.patch.object(
            subtitledl.pnUtil,
            "ACCOUNT",
            SimpleNamespace(subtitlesSDH=False, subtitlesForced=False),
        ), mock.patch.object(
            subtitledl.busy, "BusyBlockingContext"
        ), mock.patch.object(
            subtitledl, "showOptionsDialog", return_value=None
        ) as shown:
            host.downloadPlexSubtitles(video, non_playback=True, anchor=anchor)
        self.assertEqual(shown.call_args.kwargs["anchor"], anchor)

        # Verify VideoSettingsDialog forwards self.anchor when download_subs is clicked
        dlg = playersettings.VideoSettingsDialog.__new__(
            playersettings.VideoSettingsDialog
        )
        dlg.video = video
        dlg.nonPlayback = True
        dlg.viaOSD = False
        dlg.anchor = anchor
        dlg.downloadPlexSubtitles = mock.Mock(return_value=False)
        dlg.showSettings = mock.Mock()
        dlg.settingsList = mock.Mock(
            getSelectedItem=mock.Mock(
                return_value=SimpleNamespace(dataSource="download_subs")
            )
        )
        dlg.editSetting()
        dlg.downloadPlexSubtitles.assert_called_once_with(
            video, non_playback=True, anchor=anchor
        )

    def test_person_filter_passes_live_anchor_to_show_options_dialog(self):
        win = person.PersonWindow.__new__(person.PersonWindow)
        win.modern2027Layout = True
        win.filmographyFilter = None
        controls = {
            301: FakeControl(width=190, height=80, visible=True),
            300: FakeControl(width=90, height=50, visible=True),
        }
        win.getControl = lambda cid: controls[cid]
        # origin=(120, 520), label 301 width 190 + itemgap 30 -> button 300 x = 340, bottom = 570 + 8 = 578
        with mock.patch.object(person, "showOptionsDialog", return_value=None) as shown:
            win.filterButtonClicked()
        self.assertEqual(
            shown.call_args.kwargs["anchor"], (340, util.vscalei(578), "top-left")
        )

    def test_library_header_dropdown_pos_tracks_live_grouplist_widths(self):
        win = library.LibraryWindow.__new__(library.LibraryWindow)
        controls = {
            311: FakeControl(width=0, height=65, visible=False),
            211: FakeControl(width=120, height=65, visible=True),
            310: FakeControl(width=0, height=65, visible=False),
            312: FakeControl(width=150, height=65, visible=True),
            314: FakeControl(width=45, height=65, visible=True),
            215: FakeControl(width=15, height=65, visible=True),
            212: FakeControl(width=30, height=65, visible=True),
            213: FakeControl(width=0, height=65, visible=False),
            210: FakeControl(width=140, height=65, visible=True),
            313: FakeControl(width=80, height=65, visible=True),
        }
        win.getControl = lambda cid: controls[cid]

        # origin_x = 105, y = vscale(127.5), h = 65 -> bottom + 8 = 200; panel left pad = 12, top pad = 10
        # Filter (211): button x = 105 -> dropdown pos x = 117
        # ItemType (312): button x = 105 + 120 = 225 -> dropdown pos x = 237
        # Sort (210): button x = 105 + 120 + 150 + 45 + 15 + 30 = 465 -> dropdown pos x = 477
        pos_filter = win._headerDropdownPos((980, 106), (105, 198), control_id=211)
        pos_type = win._headerDropdownPos((1060, 106), (260, 198), control_id=312)
        pos_sort = win._headerDropdownPos((1160, 106), (410, 198), control_id=210)
        self.assertEqual(pos_filter[0], 117)
        self.assertEqual(pos_type[0], 237)
        self.assertEqual(pos_sort[0], 477)

    def test_version_menu_and_show_and_settings_accept_and_forward_anchor(self):
        anchor = (253, 654, "top-left")
        with mock.patch.object(
            version_show, "showOptionsDialog", return_value=None
        ) as shown_show, mock.patch.object(version_show, "options", return_value=[]):
            show_item = SimpleNamespace(
                TYPE="show",
                ratingKey="1",
                server=SimpleNamespace(uuid="s1"),
                get=lambda k, d="": d,
            )
            scope = version_show.versions.scope(show_item)
            win = SimpleNamespace(
                mediaItem=show_item,
                showVersions=(scope, [SimpleNamespace()], False),
                subItemListControl=SimpleNamespace(getSelectedItem=lambda: None),
                actionRowAnchor=lambda cid: anchor,
            )
            version_show.choose(win)
        self.assertEqual(shown_show.call_args.kwargs["anchor"], anchor)

        with mock.patch.object(
            version_settings.dialog, "showOptionsDialog", return_value=None
        ) as shown_rank:
            version_settings.edit_ranks(
                SimpleNamespace(uuid="s1"),
                {"order": list(version_settings.ranking.CRITERIA)},
                "order",
                "Ranking priority",
                dict(version_settings.ranking.CRITERIA),
                anchor=anchor,
            )
        self.assertEqual(shown_rank.call_args.kwargs["anchor"], anchor)

        # version_menu.choose uses window.actionRowAnchor(BUTTON) by default
        lookup = SimpleNamespace(failed=False)
        choice = SimpleNamespace(
            item=SimpleNamespace(server=SimpleNamespace(uuid="s1")),
            key="k1",
            edition="",
        )
        choice2 = SimpleNamespace(item=choice.item, key="k2", edition="")
        win_m = SimpleNamespace(
            video=choice.item,
            versionLookup=lookup,
            versionChoices=[choice, choice2],
            versionBest=choice,
            versionReason="resolution",
            versionMissing=False,
            versionRow=None,
            actionRowAnchor=lambda cid: anchor,
        )
        with mock.patch.object(
            version_menu, "valid", return_value=True
        ), mock.patch.object(
            version_menu, "automatic", return_value=(choice, "resolution")
        ), mock.patch.object(
            version_menu, "selected", return_value=choice
        ), mock.patch.object(
            version_menu, "heading", return_value=""
        ), mock.patch.object(
            version_menu, "describe", return_value="4K"
        ), mock.patch.object(
            version_menu, "showOptionsDialog", return_value=None
        ) as shown_vm:
            version_menu.choose(win_m)
        self.assertEqual(shown_vm.call_args.kwargs["anchor"], anchor)

    def test_artist_window_uses_artist_origin_and_no_clear_logo_shift(self):
        win = subitems.ArtistWindow.__new__(subitems.ArtistWindow)
        win.getProperty = mock.Mock(return_value="")
        controls = {
            302: FakeControl(width=70, height=70, visible=True),
            303: FakeControl(width=70, height=70, visible=True),
            304: FakeControl(width=70, height=70, visible=True),
        }
        win.getControl = lambda cid: controls[cid]
        # origin=(115, 508), 2 visible before 304 -> x = 115 + 140 + 8 = 263; y = 508 + 10 + 51 + 8 = 577
        self.assertEqual(win.actionRowAnchor(304), (263, util.vscalei(577), "top-left"))

    def test_legacy_theme_skips_action_row_control_probes(self):
        win = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
        win.getControl = mock.Mock(
            side_effect=AssertionError("must not probe controls on legacy theme")
        )
        with mock.patch.object(kodigui, "themeShipsTemplates", return_value=False):
            self.assertIsNone(win.actionRowAnchor(325, fallback=(175, 660, "top-left")))

    def test_version_menu_ready_forwards_anchor_to_confirm_choice(self):
        anchor = (253, 654, "top-left")
        choice = SimpleNamespace(
            item=SimpleNamespace(server=SimpleNamespace(uuid="s1")),
            key="k1",
            edition="",
        )
        win_m = SimpleNamespace(
            video=choice.item,
            versionPending=False,
            versionMissing=False,
            versionChoices=[choice],
            actionRowAnchor=lambda cid: anchor,
        )
        with mock.patch.object(
            version_menu, "valid", return_value=True
        ), mock.patch.object(
            version_menu, "selected", return_value=choice
        ), mock.patch.object(
            version_menu, "confirm_choice", return_value=choice
        ) as confirmed, mock.patch.object(
            version_menu.versions, "scope", return_value="s"
        ):
            self.assertTrue(version_menu.ready(win_m))
        self.assertEqual(confirmed.call_args.kwargs["anchor"], anchor)
