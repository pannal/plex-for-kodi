"""
The Modern (2027) theme's video player OSD (Plex Uno's, lib/windows/seekdialog_modern2027.py): the player opens it under the Modern (2027) theme
only; it keeps the server's now-playing callbacks while it's hidden between videos; its Settings dialog has Repeat,
Shuffle and one Kodi settings row in place of PM4K's OSD buttons and rows, and its Subtitles picker has Download
subtitles, Subtitle Delay and auto-sync. A seek that paused playback has the restarted stream play.
"""

import os
import weakref
import xml.etree.ElementTree as ET
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV
from PIL import Image, ImageOps

ENV.abort_requested = True
from plexnet.signalsmixin import SignalsMixin  # noqa: E402
from lib import player  # noqa: E402
from lib.util import T  # noqa: E402
from lib.windows import kodigui, playersettings, seekdialog, seekdialog_modern2027  # noqa: E402

from .base import MEDIA_DIR, KodiTestCase  # noqa: E402


MODERN_BUTTONS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                              'resources', 'skins', 'Main', 'media', 'script.plex', 'buttons', 'player', 'modern')


class TransportIconsTest(KodiTestCase):
    def test_previous_is_next_mirrored(self):
        # the OSD's Previous/Next pair (and the music player's, music_player_buttons.xml.tpl) is one icon facing both
        # ways, so the two show at the same size and in the same style as the row's other icons
        with Image.open(os.path.join(MODERN_BUTTONS, 'next.png')) as nxt, \
                Image.open(os.path.join(MODERN_BUTTONS, 'previous.png')) as prev:
            self.assertEqual(prev.size, nxt.size)
            self.assertEqual(prev.convert('RGBA').tobytes(), ImageOps.mirror(nxt.convert('RGBA')).tobytes())


class OpenTest(KodiTestCase):
    def test_modern2027_opens_its_osd(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=True):
            self.assertIs(player.seekDialogClass(), seekdialog_modern2027.Modern2027SeekDialog)

    def test_pm4k_keeps_its_own(self):
        with mock.patch.object(kodigui, 'themeShipsTemplates', return_value=False):
            self.assertIs(player.seekDialogClass(), seekdialog.SeekDialog)


class LifetimeTest(KodiTestCase):
    def setUp(self):
        super(LifetimeTest, self).setUp()
        from plexnet import plexapp
        from lib import util
        from tests.base import ensure_plex_interface
        ensure_plex_interface()
        for obj, name, value in ((plexapp.util, 'APP', SignalsMixin()),
                                 (plexapp, 'ACCOUNT', SimpleNamespace(hasPlexPass=lambda: False)),
                                 (player, 'PLAYER', SignalsMixin()),
                                 (util, 'MONITOR', SignalsMixin()),
                                 (kodigui.xbmcgui.WindowXMLDialog, 'setProperty', lambda *a, **k: None)):
            patcher = mock.patch.object(obj, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def dialog(self, server):
        handler = SimpleNamespace(player=SimpleNamespace(video=SimpleNamespace(server=server)),
                                  playlist=None, useAlternateSeek=False)
        return seekdialog_modern2027.Modern2027SeekDialog.create(show=False, handler=handler)

    def test_hidden_it_keeps_hearing_the_server_closed_for_good_it_doesnt(self):
        server = SignalsMixin()
        dialog = self.dialog(server)
        dialog.doClose(delete=False)
        self.assertTrue(server.has_signal('np:timelineResponse', dialog.timelineResponseCallback))
        dialog.doClose(delete=True)
        self.assertFalse(server.has_signal('np:timelineResponse', dialog.timelineResponseCallback))
        self.assertFalse(server.has_signal('np:streamTerminated', dialog.streamTerminatedCallback))

    def test_a_closed_dialog_is_collected(self):
        server = SignalsMixin()
        dialog = self.dialog(server)
        ref = weakref.ref(dialog)
        dialog.doClose(delete=True)
        del dialog
        import gc
        gc.collect()
        self.assertIsNone(ref())


class Parent(object):
    """The OSD, as its Settings dialog sees it."""
    MODERN2027_OSD = True
    _playerDebugActive = _playerNativePPIActive = False

    def __init__(self):
        self.player = SimpleNamespace(handler=SimpleNamespace(sessionID='s', playlist=None))
        self.handler = self.player.handler

    def getProperty(self, key):
        return ''

    def repeatMode(self):
        return 'off'

    def canShuffle(self):
        return True

    def isShuffled(self):
        return False


def settingsRows(parent):
    win = playersettings.VideoSettingsDialog.__new__(playersettings.VideoSettingsDialog)
    win.video = mock.MagicMock()
    win.video.mediaChoice.media.bitrate.asInt.return_value = 8000
    win.viaOSD = True
    win.nonPlayback = False
    win.parent = parent
    win.modern2027Osd = bool(getattr(parent, 'MODERN2027_OSD', False))
    win.shuffleAsked = win.vs10Asked = None
    win.getAudioAndSubtitleInfo = lambda: ('English', 'Off')
    shown = []
    win.settingsList = mock.MagicMock()
    win.settingsList.reset = lambda: None
    win.settingsList.addItems = shown.extend
    win.fitList = lambda rows: None
    win.setFocusId = lambda cid: None
    with mock.patch.object(playersettings.VideoSettingsDialog, 'qualityOverride', None):
        win.showSettings(True)
    return [mli.dataSource for mli in shown]


class SettingsTest(KodiTestCase):
    def test_the_modern2027_osds_rows(self):
        rows = settingsRows(Parent())
        self.assertEqual(rows[:3], ['audio', 'subs', 'quality'])
        self.assertIn('repeat', rows)
        self.assertIn('shuffle', rows)
        self.assertIn('kodi', rows)
        self.assertNotIn('download_subs', rows)
        self.assertNotIn('kodi_video', rows)

    def test_pm4ks_osd_keeps_its_rows(self):
        parent = Parent()
        parent.MODERN2027_OSD = False
        rows = settingsRows(parent)
        self.assertIn('download_subs', rows)
        self.assertIn('kodi_video', rows)
        self.assertNotIn('repeat', rows)


class Stream(SimpleNamespace):
    def getTitle(self, translate=None):
        return self.title


class SubtitlesTest(KodiTestCase):
    def video(self, selected=None):
        streams = [Stream(title='English', id=1), Stream(title='German', id=2)]
        video = mock.MagicMock()
        video.subtitleStreams = streams
        video.selectedSubtitleStream.return_value = selected
        video.hasSubtitles = video.hasSubtitle = selected is not None
        return video, streams

    def options(self, *args, **kwargs):
        with mock.patch.object(playersettings.util, 'getSetting', return_value=''), \
                mock.patch.object(playersettings.plexnet.util, 'ACCOUNT', SimpleNamespace(subtitlesForced=1)), \
                mock.patch.object(playersettings.xbmc, 'getCondVisibility', return_value=False):
            return playersettings.subtitleOptions(*args, **kwargs)

    def test_the_modern2027_osds_picker(self):
        video, streams = self.video(selected=None)
        video.selectedSubtitleStream.side_effect = [None, streams[0]]
        video.hasSubtitles = video.hasSubtitle = True
        options, idx = self.options(video, True, object())
        labels = [o[1] for o in options]
        self.assertEqual(labels[0], T(32481, 'Off'))
        self.assertIn(T(33703, 'Download subtitles'), labels)
        self.assertIn(T(32406, 'Subtitle Delay'), labels)
        self.assertEqual(idx, 0)

    def test_pm4ks_picker_unchanged(self):
        video, streams = self.video(selected=None)
        options, idx = self.options(video)
        self.assertEqual([label for _choice, label in options], ['None', 'English', 'German'])
        self.assertIsNone(idx)


class SeekPlaysOnTest(KodiTestCase):
    def handler(self, unpause):
        patcher = mock.patch.object(player.SeekPlayerHandler, 'isDirectPlay', False)
        patcher.start()
        self.addCleanup(patcher.stop)
        handler = player.SeekPlayerHandler.__new__(player.SeekPlayerHandler)
        handler.unPauseAfterSeek = unpause
        handler.player = SimpleNamespace(playState='paused', STATE_PAUSED='paused', pauseAfterPlaybackStarted=False,
                                         _playVideo=mock.Mock())
        return handler

    def test_a_pause_for_the_seek_plays_on(self):
        handler = self.handler(True)
        handler.seek(60000)
        self.assertFalse(handler.player.pauseAfterPlaybackStarted)
        self.assertFalse(handler.unPauseAfterSeek)

    def test_a_real_pause_stays(self):
        handler = self.handler(False)
        handler.seek(60000)
        self.assertTrue(handler.player.pauseAfterPlaybackStarted)

class QueueBackTest(KodiTestCase):
    def test_back_from_the_queue_closes_the_overlay_before_playback_can_stop(self):
        from lib.windows import seekdialog_modern2027
        from kodi_six import xbmcgui
        win = seekdialog_modern2027.Modern2027SeekDialog.__new__(seekdialog_modern2027.Modern2027SeekDialog)
        win.getFocusId = lambda: win.QUEUE_LIST_ID
        win._focusArrived = None
        win._ignoreInput = False
        win.resetTimeout = mock.Mock()
        win.hideOSD = mock.Mock()
        win.stop = mock.Mock()
        with mock.patch.object(seekdialog_modern2027.kodigui, 'forwardSelectDialogAction', return_value=False):
            win.onAction(xbmcgui.ACTION_NAV_BACK)
        win.hideOSD.assert_called_once_with()
        win.stop.assert_not_called()


class InlineOsdLayoutAndFocusTest(KodiTestCase):
    @staticmethod
    def compile_modern2027(template_name, panel_crossfade=True):
        import copy
        import tempfile
        import xml.etree.ElementTree as ET
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data
        from tests.base import make_engine

        context = copy.deepcopy(TEMPLATE_CONTEXTS)
        context['core']['panel_crossfade'] = panel_crossfade
        engine = make_engine(tempfile.mkdtemp(prefix='um4k-osd-pr5-'))
        engine.prepare_loader([engine.custom_template_dir, engine.theme_dir('modern-2027'), engine.template_dir])
        return ET.fromstring(engine.compile(template_name, prepare_template_data('modern-2027', context)))

    def test_safe_zone_clock_and_ends_at_aligned_at_top_right(self):
        root = self.compile_modern2027('script-plex-seek_dialog.xml.tpl')
        labels = [ctrl for ctrl in root.iter('control') if ctrl.get('type') == 'label']

        title = next(lbl for lbl in labels if lbl.findtext('label') == '$INFO[Window.Property(osd.title)]')
        subtitle = next(lbl for lbl in labels if lbl.findtext('label') == '$INFO[Window.Property(osd.subtitle)]')
        clock = next(lbl for lbl in labels if lbl.findtext('label') == '$INFO[System.Time]')
        ends_at = [lbl for lbl in labels if 'Window.Property(time.ends_label)' in (lbl.findtext('label') or '')]

        # 4K OLED-safe corner grid: 32px 4K (16 XML) side margins, 28px 4K (14 XML) top margin.
        # Title and upper clock sit at 60% white (99FFFFFF); subtitle and Ends at sit at 40% white (66FFFFFF).
        self.assertEqual(title.findtext('posx'), '16')
        self.assertEqual(title.findtext('textcolor'), '99FFFFFF')
        self.assertEqual(subtitle.findtext('posx'), '16')
        self.assertEqual(subtitle.findtext('textcolor'), '66FFFFFF')
        self.assertEqual(clock.findtext('right'), '16')
        self.assertEqual(clock.findtext('posy'), '14')
        self.assertEqual(clock.findtext('textcolor'), '99FFFFFF')
        self.assertEqual(len(ends_at), 3)
        for lbl in ends_at:
            self.assertEqual(lbl.findtext('right'), '16')
            self.assertEqual(lbl.findtext('posy'), '51')
            self.assertEqual(lbl.findtext('textcolor'), '66FFFFFF')
            self.assertIsNone(lbl.find('posx'))

    def test_music_now_playing_clock_matches_60px_safe_zone(self):
        root = self.compile_modern2027('script-plex-music_player.xml.tpl')
        clock = next(
            ctrl for ctrl in root.iter('control')
            if ctrl.get('type') == 'label' and ctrl.findtext('label') == '$INFO[System.Time]'
        )
        self.assertEqual(clock.findtext('right'), '60')

    def test_inline_bar_geometry_matches_python_constants_and_menu_anchor(self):
        root = self.compile_modern2027('script-plex-seek_dialog.xml.tpl')
        cls = seekdialog_modern2027.Modern2027SeekDialog
        self.assertEqual((cls.BAR_X, cls.BAR_RIGHT, cls.SEEK_IMAGE_WIDTH), (250, 1654, 1404))
        self.assertEqual((cls.BAR_Y, cls.BAR_BOTTOM), (992, 1034))
        self.assertEqual(playersettings.OSD_MENU_ANCHOR, (1904, 976, 'bottom-right'))

        # Corner clusters hug 16px (32px 4K) margins; left cluster aligns left so hidden buttons shrink inward
        left_cluster = root.find(".//control[@id='450']")
        right_cluster = root.find(".//control[@id='460']")
        self.assertEqual((left_cluster.findtext('posx'), left_cluster.findtext('align')), ('16', 'left'))
        self.assertEqual((right_cluster.findtext('right'), right_cluster.findtext('align')), ('16', 'right'))

        # Seekbar progress controls match default SEEK_IMAGE_WIDTH and use the 1496 midpoint mask
        for cid in ('200', '201', '206'):
            ctrl = root.find(".//control[@id='{}']".format(cid))
            self.assertEqual(ctrl.findtext('width'), '1404', cid)
            self.assertEqual(ctrl.find('midtexture').get('diffuse'), 'script.plex/masks/seekbar-mask-1496.png', cid)

        # Track image uses border="4" 9-slice so rounded caps never distort across dynamic widths
        track = root.find(".//control[@id='209']")
        self.assertIsNotNone(track)
        self.assertEqual(track.findtext('width'), '1404')
        self.assertEqual(track.find('texture').get('border'), '4')

        # Timeline button 100 has full 42px height without static hitrect so setWidth() expands click area
        timeline_btn = root.find(".//control[@id='100']")
        self.assertEqual((timeline_btn.findtext('width'), timeline_btn.findtext('height')), ('1404', '42'))
        self.assertIsNone(timeline_btn.find('hitrect'))

        # BIF preview sits cleanly above the 992px inline bar top
        bif = root.find(".//control[@id='300']")
        self.assertEqual(bif.findtext('posy'), '804')

        # Skip pill is neutral translucent dark bordered with gold skip icon and crisp white text
        skip = root.find(".//control[@id='791']")
        self.assertEqual(skip.findtext('height'), '38')
        self.assertEqual(skip.find('texturefocus').get('colordiffuse'), 'E03A3A40')
        self.assertEqual(skip.find('texturenofocus').get('colordiffuse'), 'CC1E1E22')
        self.assertEqual(skip.findtext('textcolor'), 'FFFFFFFF')
        self.assertEqual(skip.findtext('focusedcolor'), 'FFFFFFFF')
        self.assertEqual(skip.findtext('ondown'), '403')
        skip_icons = [
            img
            for img in root.iter('control')
            if img.get('type') == 'image'
            and img.findtext('texture') == 'script.plex/modern-2027/buttons/player/osd/skip-marker.png'
        ]
        self.assertTrue(skip_icons)
        self.assertEqual(skip_icons[0].findtext('colordiffuse'), 'FFE5A00D')
        skip_overlay = next(
            gl
            for gl in root.iter('control')
            if gl.get('type') == 'grouplist'
            and any(
                img.findtext('texture') == 'script.plex/modern-2027/buttons/player/osd/skip-marker.png'
                for img in gl.iter('control')
            )
        )
        self.assertIn('show.markerSkip', skip_overlay.findtext('visible') or '')
        self.assertTrue(
            any(a.text == 'Hidden' for a in skip_overlay.findall('animation')),
            'Skip glyph overlay grouplist must own Hidden fade so spacer/label stay intact during fade',
        )
        for child in skip_overlay.findall('control'):
            self.assertIsNone(child.find('visible'))

        # Playing-item NOW badge is localized via string 35222 and wide enough for translations
        xml_text = ET.tostring(root, encoding='unicode')
        self.assertIn('[UPPERCASE]$ADDON[script.plexmod 35222][/UPPERCASE]', xml_text)
        self.assertNotIn('<label>NOW</label>', xml_text)

        # Multipart remaining-time labels with time.add enable scroll so suffixes do not truncate,
        # and all elapsed (211) and remaining (212) time labels are wide enough for 3+ hour H:MM:SS
        # durations even when font8 falls back to 23px font10 (e.g. "-3:48:25").
        elapsed_labels = [
            ctrl
            for ctrl in root.find(".//control[@id='211']").findall("control[@type='label']")
            if 'PlaySpeed' not in (ctrl.findtext('label') or '')
        ]
        self.assertEqual(len(elapsed_labels), 4)
        for lbl in elapsed_labels:
            self.assertGreaterEqual(int(lbl.findtext('width')), 116)

        remaining_labels = root.find(".//control[@id='212']").findall("control[@type='label']")
        self.assertEqual(len(remaining_labels), 4)
        for lbl in remaining_labels:
            self.assertGreaterEqual(int(lbl.findtext('width')), 128)

        time_add_labels = [
            ctrl
            for ctrl in root.iter('control')
            if ctrl.get('type') == 'label' and 'time.add' in (ctrl.findtext('label') or '')
        ]
        self.assertEqual(len(time_add_labels), 3)
        for lbl in time_add_labels:
            self.assertEqual(lbl.findtext('scroll'), 'true')

    def test_dpad_focus_chain_across_inline_bar_skip_and_drawers(self):
        root = self.compile_modern2027('script-plex-seek_dialog.xml.tpl')

        def nav(cid):
            ctrl = root.find(".//control[@id='{}']".format(cid))
            return {
                tag: [el.text for el in ctrl.findall(tag)]
                for tag in ('onleft', 'onright', 'onup', 'ondown')
            }

        # Inline buttons chain horizontally around the seekbar (100): moving inward from either cluster
        # (409 Right or 413 Left) enters the seekbar, while outer edges wrap (404 Left <-> 403 Right).
        # Up reaches Skip pill (791) or closes OSD; Down opens Chapters (501) in 1 press.
        self.assertEqual(nav('404'), {'onleft': ['403'], 'onright': ['406'], 'onup': ['791'], 'ondown': ['501']})
        self.assertEqual(nav('406'), {'onleft': ['404'], 'onright': ['409'], 'onup': ['791'], 'ondown': ['501']})
        self.assertEqual(nav('409'), {'onleft': ['406'], 'onright': ['100'], 'onup': ['791'], 'ondown': ['501']})
        self.assertEqual(nav('413'), {'onleft': ['100'], 'onright': ['412'], 'onup': ['791'], 'ondown': ['501']})
        self.assertEqual(nav('412'), {'onleft': ['413'], 'onright': ['403'], 'onup': ['791'], 'ondown': ['501']})
        self.assertEqual(nav('403'), {'onleft': ['412'], 'onright': ['404'], 'onup': ['791'], 'ondown': ['501']})
        # Timeline (100) is a regular stop in the row until OK selects it for seeking.
        # Up reaches Skip pill (791) or closes OSD, Down opens Chapters (501) in 1 press.
        self.assertEqual(
            nav('100'),
            {'onleft': ['409'], 'onright': ['413'], 'onup': ['791'], 'ondown': ['501']},
        )
        self.assertEqual(nav('501'), {'onleft': ['noop'], 'onright': ['noop'], 'onup': ['406'], 'ondown': ['511']})
        self.assertEqual(nav('511'), {'onleft': ['noop'], 'onright': ['noop'], 'onup': ['501'], 'ondown': ['noop']})

        # Verify Kodi focus traversal from default focus (406) reaches every control, including
        # when optional inline buttons (404, 409, 413, 412) are hidden.
        def kodi_move(start, direction, visible_ids):
            cur = start
            seen = set()
            while True:
                targets = nav(cur)[direction]
                if not targets or targets[0] == 'noop':
                    return start
                nxt = targets[0]
                if nxt in visible_ids:
                    return nxt
                if nxt in seen:
                    return start
                seen.add(nxt)
                cur = nxt

        all_ids = {'100', '404', '406', '409', '413', '412', '403', '791', '501', '511'}
        # From 406 (default), Right moves through Next (409) and the seekbar (100) to VS10.
        self.assertEqual(kodi_move('406', 'onright', all_ids), '409')
        self.assertEqual(kodi_move('409', 'onright', all_ids), '100')
        self.assertEqual(kodi_move('100', 'onleft', all_ids), '409')
        self.assertEqual(kodi_move('100', 'onright', all_ids), '413')
        # From 406, Left wraps across outer edge to Settings -> CC -> VS10 -> Seekbar (100)
        walk = ['406']
        for _ in range(5):
            walk.append(kodi_move(walk[-1], 'onleft', all_ids))
        self.assertEqual(walk, ['406', '404', '403', '412', '413', '100'])
        self.assertEqual(kodi_move('403', 'onright', all_ids), '404')
        # Down from inline buttons or seekbar opens Chapters (501) -> Play queue (511); Up returns to 406
        self.assertEqual(kodi_move('406', 'ondown', all_ids), '501')
        self.assertEqual(kodi_move('100', 'ondown', all_ids), '501')
        self.assertEqual(kodi_move('501', 'ondown', all_ids), '511')
        self.assertEqual(kodi_move('501', 'onup', all_ids), '406')
        # With optional buttons hidden, Right from Play (406) or Left from Settings (403) enters Seekbar (100),
        # while outer wrap still connects Play (406) <-> Settings (403).
        minimal_ids = {'100', '406', '403', '501', '511'}
        self.assertEqual(kodi_move('406', 'onright', minimal_ids), '100')
        self.assertEqual(kodi_move('100', 'onright', minimal_ids), '403')
        self.assertEqual(kodi_move('100', 'onleft', minimal_ids), '406')
        self.assertEqual(kodi_move('406', 'onleft', minimal_ids), '403')
        self.assertEqual(kodi_move('403', 'onleft', minimal_ids), '100')
        self.assertEqual(kodi_move('403', 'onright', minimal_ids), '406')
        # With Subtitles shown and Prev/Next/VS10 hidden, Left from Subtitles enters Seekbar and Right from Settings wraps to Play
        subs_only_ids = {'100', '406', '412', '403', '501', '511'}
        self.assertEqual(kodi_move('412', 'onleft', subs_only_ids), '100')
        self.assertEqual(kodi_move('100', 'onright', subs_only_ids), '412')
        self.assertEqual(kodi_move('403', 'onright', subs_only_ids), '406')
        self.assertEqual(kodi_move('406', 'onleft', subs_only_ids), '403')

        cls = seekdialog_modern2027.Modern2027SeekDialog
        for cid in (
            cls.MAIN_BUTTON_ID,
            cls.PREV_BUTTON_ID,
            cls.PLAY_PAUSE_BUTTON_ID,
            cls.NEXT_BUTTON_ID,
            cls.VS10_BUTTON_ID,
            cls.SUBTITLE_BUTTON_ID,
            cls.SETTINGS_BUTTON_ID,
            cls.SKIP_MARKER_BUTTON_ID,
        ):
            self.assertIn(cid, cls.OSD_TOP_IDS)

    def test_timeline_glows_on_focus_even_before_ok_without_floating_labels(self):
        root = self.compile_modern2027('script-plex-seek_dialog.xml.tpl')
        for label in root.findall(".//control[@id='801']//control[@type='label']"):
            self.assertNotIn('Control.HasFocus(', label.findtext('visible', ''))

        timeline = root.find(".//control[@id='101']")
        glow = timeline.find("control[@type='image']")
        self.assertIsNotNone(glow)
        self.assertEqual(int(glow.get('id')), seekdialog_modern2027.Modern2027SeekDialog.SEEKBAR_GLOW_ID)
        self.assertEqual(glow.findtext('visible'), 'Control.HasFocus(100)')
        fade = glow.find("animation[@effect='fade']")
        self.assertGreater(int(fade.get('end')), 50)
        self.assertEqual(fade.get('condition'), 'String.IsEmpty(Window.Property(timeline.active))')
        track = root.find(".//control[@id='209']")
        for size, offset in (('width', 'posx'), ('height', 'posy')):
            self.assertEqual(int(glow.findtext(size)) + 2 * int(glow.findtext(offset)), int(track.findtext(size)))

        # The center stays clear, with a thin edge and a soft falloff beyond the track.
        with Image.open(os.path.join(MEDIA_DIR, glow.findtext('texture'))) as image:
            alpha = image.getchannel('A')
            profile = [alpha.getpixel((image.width // 2, y)) for y in range(image.height // 2)]
            self.assertEqual(profile[0], 0)
            self.assertEqual(profile[-4:], [0] * 4)
            # Sample the glow just outside the one-pixel outline, before and after OK.
            self.assertGreater(max(profile), 100)
            halo = profile[profile.index(max(profile)) - 1] / 255
            self.assertEqual(round(halo * int(fade.get('end'))), 21)
            self.assertEqual(round(halo * 100), 30)
            self.assertGreaterEqual(len(set(profile[: profile.index(max(profile))])), 4)
            self.assertEqual(alpha.tobytes(), ImageOps.flip(alpha).tobytes())
            self.assertEqual(alpha.tobytes(), ImageOps.mirror(alpha).tobytes())

    def test_skinny_drawer_pills_and_one_press_slide_up_animation(self):
        animated = self.compile_modern2027('script-plex-seek_dialog.xml.tpl', panel_crossfade=True)
        static = self.compile_modern2027('script-plex-seek_dialog.xml.tpl', panel_crossfade=False)

        chapters_prop = '$INFO[Window.Property(chapters.label)]'
        queue_prop = '$INFO[Window.Property(queue.label)]'

        # Centered skinny 26px bordered pills with downward chevron below inline bar (12 XML / 24px 4K bottom margin)
        pills_group = animated.find(".//control[@id='520']")
        self.assertIsNotNone(pills_group)
        pill_list = pills_group.find("control[@type='grouplist']")
        self.assertEqual(pill_list.findtext('align'), 'center')
        self.assertEqual(pill_list.findtext('posy'), '38r')
        self.assertEqual(pill_list.findtext('height'), '26')

        # Upward-chevron pills (521/522) are gone now that buttons are the default focus and Back exits the seekbar
        for cid in ('521', '522'):
            self.assertIsNone(animated.find(".//control[@id='{}']".format(cid)), cid)
        pill_labels = [
            (grp.findtext('visible'), grp.find(".//control[@type='label']/label").text)
            for grp in pill_list.findall("control[@type='group']")
        ]
        self.assertEqual(
            pill_labels,
            [
                ('!String.IsEmpty(Window.Property(has.chapters))', chapters_prop),
                ('!String.IsEmpty(Window.Property(has.queue))', queue_prop),
            ],
        )
        for grp in pill_list.findall("control[@type='group']"):
            chevrons = [
                img
                for img in grp.iter('control')
                if img.get('type') == 'image'
                and img.findtext('texture') == 'script.plex/indicators/angle-small-down.png'
            ]
            self.assertEqual(len(chevrons), 1)
            lbl = grp.find(".//control[@type='label']")
            self.assertNotEqual(lbl.findtext('scroll'), 'true')
            if lbl.findtext('label') == queue_prop:
                self.assertGreaterEqual(int(grp.findtext('width')), 172)
                self.assertGreaterEqual(int(lbl.find('width').get('max')), 140)

        # 1-press Down slide-up animation (time=180) enabled by default, disabled when ui_no_crossfade is on
        for group_id, active_label in (('500', chapters_prop), ('510', queue_prop)):
            grp_anim = animated.find(".//control[@id='{}']".format(group_id))
            anim = grp_anim.find("animation[@type='Conditional']")
            self.assertIsNotNone(anim, group_id)
            slide = anim.find("effect[@type='slide']")
            self.assertIsNotNone(slide, group_id)
            self.assertEqual(slide.get('time'), '180')
            self.assertEqual(slide.get('end'), '0,301')

            # Drawer cards align to 60px safe-zone grid with left-aligned captions and NOW badge
            card_list = grp_anim.find("control[@type='fixedlist']")
            first_card_img = card_list.find("itemlayout/control/control[@type='image']")
            self.assertEqual(first_card_img.findtext('posx'), '60', group_id)
            first_card_lbl = card_list.find("itemlayout/control/control[@type='label']")
            self.assertEqual(first_card_lbl.findtext('align'), 'left', group_id)

            # Active drawer highlights its matching right-aligned tab pill with white label + gold dot
            tabs_gl = grp_anim.find("control[@type='grouplist']")
            self.assertEqual(tabs_gl.findtext('right'), '60')
            tab_colors = {
                tab.find(".//control[@type='label']/label").text: tab.find(".//control[@type='label']/textcolor").text
                for tab in tabs_gl.findall("control[@type='group']")
            }
            self.assertEqual(set(tab_colors.keys()), {chapters_prop, queue_prop})
            self.assertEqual(tab_colors[active_label], 'FFFFFFFF')
            for tab in tabs_gl.findall("control[@type='group']"):
                lbl = tab.find(".//control[@type='label']")
                self.assertNotEqual(lbl.findtext('scroll'), 'true', group_id)
                if lbl.findtext('label') == queue_prop:
                    self.assertGreaterEqual(int(tab.findtext('width')), 172, group_id)
                    self.assertGreaterEqual(int(lbl.find('width').get('max')), 140, group_id)

            grp_static = static.find(".//control[@id='{}']".format(group_id))
            self.assertIsNone(grp_static.find(".//effect[@type='slide']"))

    def test_play_pause_button_click_toggles_playback(self):
        win = seekdialog_modern2027.Modern2027SeekDialog.__new__(seekdialog_modern2027.Modern2027SeekDialog)
        win._ignoreInput = False
        win._playPauseInputAt = None
        ENV.builtins.clear()
        win.onClick(win.PLAY_PAUSE_BUTTON_ID)
        self.assertTrue(ENV.builtin_called('PlayerControl(Play)'))
        self.assertIsNotNone(win._playPauseInputAt)

    def test_dynamic_inline_layout_expands_seekbar(self):
        from .modern2027_osd_fixture import Control

        win = seekdialog_modern2027.Modern2027SeekDialog.__new__(seekdialog_modern2027.Modern2027SeekDialog)
        props = {}
        win.getProperty = lambda k: props.get(k, '')
        controls = {
            cid: Control(y=cid)
            for cid in (
                win.ELAPSED_GROUP_ID,
                win.REMAINING_GROUP_ID,
                win.SEEKBAR_GROUP_ID,
                win.SEEKBAR_TRACK_ID,
                win.SEEKBAR_GLOW_ID,
                win.TIMELINE_GROUP_ID,
                win.MAIN_BUTTON_ID,
                win.SEEK_IMAGE_ID,
                win.POSITION_IMAGE_ID,
                win.CACHE_IMAGE_ID,
            )
        }
        win.seekbarControl = controls[win.SEEK_IMAGE_ID]
        win.positionControl = controls[win.POSITION_IMAGE_ID]
        win.cacheControl = controls[win.CACHE_IMAGE_ID]
        win._barWidths = {win.positionControl: 100}
        win._layoutControls = {
            'elapsed': (controls[win.ELAPSED_GROUP_ID], 1000),
            'remaining': (controls[win.REMAINING_GROUP_ID], 1000),
            'seekbar': (controls[win.SEEKBAR_GROUP_ID], 1009),
            'track': controls[win.SEEKBAR_TRACK_ID],
            'glow': controls[win.SEEKBAR_GLOW_ID],
            'timeline_group': (controls[win.TIMELINE_GROUP_ID], 1009),
            'timeline_btn': controls[win.MAIN_BUTTON_ID],
        }

        cases = [
            # (prev, next, vs10, subs) -> (bar_x, bar_right, bar_w, elapsed_x, remaining_x)
            (('1', '1', '1', '1'), (250, 1654, 1404, 236, 1668)),
            (('', '1', '', '1'), (205, 1699, 1494, 191, 1713)),
            (('', '', '', ''), (160, 1744, 1584, 146, 1758)),
            (('1', '1', '', ''), (250, 1744, 1494, 236, 1758)),
            (('', '', '1', '1'), (160, 1654, 1494, 146, 1668)),
        ]
        for flags, expected in cases:
            with self.subTest(flags=flags):
                props['nav.previous'], props['nav.next'], props['nav.vs10'], props['nav.quick_subtitles'] = flags
                win._barWidths[win.positionControl] = 100
                win.updateInlineLayout()
                bar_x, bar_right, bar_w, elapsed_x, remaining_x = expected
                self.assertEqual((win.BAR_X, win.BAR_RIGHT, win.SEEK_IMAGE_WIDTH), (bar_x, bar_right, bar_w))
                self.assertEqual(controls[win.ELAPSED_GROUP_ID].position, (elapsed_x, 1000))
                self.assertEqual(controls[win.REMAINING_GROUP_ID].position, (remaining_x, 1000))
                self.assertEqual(controls[win.SEEKBAR_GROUP_ID].position, (bar_x, 1009))
                self.assertEqual(controls[win.TIMELINE_GROUP_ID].position, (bar_x, 1009))
                for cid in (
                    win.SEEKBAR_TRACK_ID,
                    win.MAIN_BUTTON_ID,
                    win.SEEK_IMAGE_ID,
                    win.POSITION_IMAGE_ID,
                    win.CACHE_IMAGE_ID,
                ):
                    self.assertEqual(controls[cid].width, bar_w, cid)
                self.assertEqual(controls[win.SEEKBAR_GLOW_ID].width, bar_w + 16)
                self.assertEqual(win._barWidths, {})

        # 3-hour movie (duration >= 1h) or multipart time.add widens elapsed/remaining slots to 116/128
        # so "-3:48:25" and "3:48:25" never collide with the corner buttons or truncate.
        long_cases = [
            (('1', '1', '1', '1'), 3 * 3600 * 1000, '', (290, 1618, 1328, 276, 1632)),
            (('', '', '1', '1'), 3 * 3600 * 1000, '', (200, 1618, 1418, 186, 1632)),
            (('', '', '', ''), 3 * 3600 * 1000, '', (200, 1708, 1508, 186, 1722)),
            (('1', '1', '1', '1'), 48 * 60 * 1000, ' (+45m)', (290, 1618, 1328, 276, 1632)),
        ]
        for flags, duration_ms, time_add, expected in long_cases:
            with self.subTest(flags=flags, duration_ms=duration_ms, time_add=time_add):
                props['nav.previous'], props['nav.next'], props['nav.vs10'], props['nav.quick_subtitles'] = flags
                props['time.add'] = time_add
                win._duration = duration_ms
                win._barWidths[win.positionControl] = 100
                win.updateInlineLayout()
                bar_x, bar_right, bar_w, elapsed_x, remaining_x = expected
                self.assertEqual((win.BAR_X, win.BAR_RIGHT, win.SEEK_IMAGE_WIDTH), (bar_x, bar_right, bar_w))
                self.assertEqual(controls[win.ELAPSED_GROUP_ID].position, (elapsed_x, 1000))
                self.assertEqual(controls[win.REMAINING_GROUP_ID].position, (remaining_x, 1000))
                self.assertEqual(controls[win.SEEKBAR_GROUP_ID].position, (bar_x, 1009))
                self.assertEqual(controls[win.SEEKBAR_TRACK_ID].width, bar_w)
                self.assertEqual(controls[win.SEEKBAR_GLOW_ID].width, bar_w + 16)
                self.assertEqual(win._barWidths, {})

    def test_skin_seekbar_fade_cover_is_rendered_behind_modern2027_osd(self):
        import copy
        from lib.templating.context import TEMPLATE_CONTEXTS
        from lib.templating.core import prepare_template_data
        from tests.base import make_engine

        def compile_seek(theme, resolution=None):
            context = copy.deepcopy(TEMPLATE_CONTEXTS)
            if resolution is not None:
                context['core']['resolution'] = resolution
                context['core']['needs_scaling'] = True
            engine = make_engine(self.mktemp(), context=context)
            engine.prepare_loader([engine.custom_template_dir] + engine.theme_dirs(theme) + [engine.template_dir])
            return ET.fromstring(
                engine.compile('script-plex-seek_dialog.xml.tpl', prepare_template_data(theme, context))
            )

        for theme in ('modern-2027', 'modern-2027-compact'):
            with self.subTest(theme=theme):
                root = compile_seek(theme)
                osd = root.find(".//control[@id='802']")
                self.assertIsNotNone(osd)
                groups = osd.findall("control[@type='group']")
                self.assertGreaterEqual(len(groups), 2)

                cover_group = groups[0]
                self.assertEqual(
                    cover_group.findtext('visible'),
                    'String.IsEmpty(Window.Property(is_plextuary)) + !Window.IsVisible(sliderdialog) + '
                    '[Window.IsVisible(seekbar) | Window.IsVisible(videoosd) | Player.ShowInfo]',
                )
                hidden_anim = cover_group.find("animation[@effect='fade']")
                self.assertIsNotNone(hidden_anim)
                self.assertEqual(
                    (hidden_anim.get('start'), hidden_anim.get('end'), hidden_anim.text),
                    ('100', '0', 'Hidden'),
                )
                cover_img = cover_group.find("control[@type='image']")
                self.assertIsNotNone(cover_img)
                self.assertEqual(cover_img.findtext('texture'), 'script.plex/player-fade.png')
                self.assertEqual(cover_img.findtext('colordiffuse'), 'FF080808')
                self.assertEqual(
                    (
                        cover_img.findtext('posx'),
                        cover_img.findtext('posy'),
                        cover_img.findtext('width'),
                        cover_img.findtext('height'),
                    ),
                    ('0', '0', '1920', '1080'),
                )

                # Theme bar-fade shading stays layered above the skin-seekbar cover
                bar_textures = [img.findtext('texture') for img in groups[1].findall("control[@type='image']")]
                self.assertEqual(bar_textures, ['script.plex/player-bar-fade.png', 'script.plex/player-bar-fade.png'])

        # Ultrawide scaling keeps the cover full-bleed across the whole display
        wide_root = compile_seek('modern-2027', resolution=(2560, 1080))
        wide_cover = wide_root.find(".//control[@id='802']/control[@type='group'][1]/control[@type='image']")
        self.assertIsNotNone(wide_cover)
        self.assertEqual(wide_cover.findtext('texture'), 'script.plex/player-fade.png')
        self.assertEqual(
            (wide_cover.findtext('posx'), wide_cover.findtext('width'), wide_cover.findtext('height')),
            ('0', '1920', '1080'),
        )

        # Base themes keep their original settings.visible guard because base video_settings_dialog draws its own cover
        base_root = compile_seek('modern')
        base_cover = base_root.find(".//control[@id='802']/control[@type='group'][1]")
        self.assertEqual(
            base_cover.findtext('visible'),
            'String.IsEmpty(Window.Property(is_plextuary)) + String.IsEmpty(Window.Property(settings.visible)) + '
            '[Window.IsVisible(seekbar) | Window.IsVisible(videoosd) | Player.ShowInfo]',
        )
