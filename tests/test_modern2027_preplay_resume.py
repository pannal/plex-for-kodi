"""
Pre-play's Resume and Restart, Plex Uno's way (the Modern (2027) theme): a part-watched video's Play splits into Resume, with the
time left ("50m left"), and Restart; Resume is focused, Resume plays on from where it stopped and Restart from the start,
neither asking first. A theme without the two buttons (PM4K's own) keeps Play and its In Progress menu.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import util  # noqa: E402
from lib.windows import preplay  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def video(offset=0, duration=3600000):
    v = mock.Mock()
    v.viewOffset.asInt.return_value = offset
    v.duration.asInt.return_value = duration
    return v


def window(item, resume_buttons=True, from_watchlist=False):
    w = preplay.PrePlayWindow.__new__(preplay.PrePlayWindow)
    w.video = item
    w.fromWatchlist = from_watchlist
    w.startOver = False
    w.hasResumeButtons = resume_buttons
    w._props = {}
    w.setProperty = lambda key, value: w._props.__setitem__(key, value)
    w.getProperty = lambda key: w._props.get(key, '')
    w.setFocusId = mock.Mock()
    w.getFocusId = mock.Mock(return_value=0)
    w.waitForVisibility = mock.Mock()
    return w


class ProgressPropertiesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_a_part_watched_video_shows_resume_with_the_time_left(self):
        w = window(video(offset=600000))
        w.setProgressProperties()
        self.assertEqual(w.getProperty('in.progress'), '1')
        self.assertEqual(w.getProperty('resume.timeleft'), '50m left')

    def test_long_times_left_in_hours(self):
        w = window(video(offset=60000, duration=7200000))
        w.setProgressProperties()
        self.assertEqual(w.getProperty('resume.timeleft'), '1h59m left')

    def test_unwatched_a_watchlist_item_or_no_duration_keep_play(self):
        for w in (window(video()), window(video(offset=600000), from_watchlist=True),
                  window(video(offset=600000, duration=0))):
            w._props['in.progress'] = '1'  # left over from the previous video
            w.setProgressProperties()
            self.assertEqual(w.getProperty('in.progress'), '')
            self.assertEqual(w.getProperty('resume.timeleft'), '')


class ResumeRestartTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_resume_and_restart_play_without_asking(self):
        for control_id, resume in ((preplay.PrePlayWindow.RESUME_BUTTON_ID, True),
                                   (preplay.PrePlayWindow.RESTART_BUTTON_ID, False)):
            w = window(video(offset=600000))
            w.playVideo = mock.Mock()
            with self.subTest(control_id):
                w.onClick(control_id)
            w.playVideo.assert_called_once_with(resume=resume)

    def test_a_given_choice_skips_the_in_progress_menu(self):
        util.setSetting('assume_resume', False)
        w = window(video(offset=600000))
        with mock.patch.object(preplay.dropdown, 'showDropdown') as menu:
            self.assertTrue(w.resumeChoice(resume=True))
            self.assertFalse(w.resumeChoice(resume=False))
        menu.assert_not_called()

    def test_resume_menu_uses_the_picker_for_the_active_theme(self):
        util.setSetting('assume_resume', False)
        for modern, picker in ((True, 'showDetailMenu'), (False, 'showDropdown')):
            w = window(video(offset=600000), resume_buttons=modern)
            w.dialogProps = None
            with self.subTest(modern=modern), mock.patch.object(preplay.dropdown, picker) as menu:
                menu.side_effect = [{'key': 'resume'}, {'key': 'play'}, None]
                self.assertTrue(w.resumeChoice())
                self.assertFalse(w.resumeChoice())
                self.assertIsNone(w.resumeChoice())
                self.assertEqual(menu.call_count, 3)


class FocusTest(KodiTestCase):
    def test_resume_receives_focus_after_the_loader_releases_the_visible_row(self):
        w = window(video(offset=600000))
        events = []
        def load():
            w.setProperty('in.progress', '1')
            w.setProperty('initialized', '1')
            events.append('loader closed')
        w.loadVideoDetails = load
        w.setFocusId.side_effect = events.append
        with mock.patch.object(preplay.kodigui, 'waitForVisibility'):
            w.setup()
        self.assertEqual(events, ['loader closed', w.RESUME_BUTTON_ID])

    def test_resume_is_focused_when_the_theme_has_it(self):
        w = window(video(offset=600000))
        w._props['in.progress'] = '1'
        w.focusPlayButton()
        w.setFocusId.assert_called_with(preplay.PrePlayWindow.RESUME_BUTTON_ID)

    def test_play_stays_focused_without_the_buttons(self):
        w = window(video(offset=600000), resume_buttons=False)
        w._props['in.progress'] = '1'
        w.focusPlayButton()
        w.setFocusId.assert_called_with(preplay.PrePlayWindow.PLAY_BUTTON_ID)


class ButtonIdsTest(KodiTestCase):
    """305 and 307 are Resume and Restart under the Modern (2027) theme, and Settings and Media under PM4K's themes."""

    def clicked(self, control_id, resume_buttons):
        w = window(video(offset=600000), resume_buttons=resume_buttons)
        w.sidebarClicked = mock.Mock(return_value=False)
        for name in ('playVideo', 'settingsButtonClicked', 'mediaButtonClicked'):
            setattr(w, name, mock.Mock())
        w.onClick(control_id)
        return w

    def test_pm4k_themes_open_settings_and_media(self):
        w = self.clicked(305, resume_buttons=False)
        w.settingsButtonClicked.assert_called_once_with()
        w.playVideo.assert_not_called()
        w = self.clicked(307, resume_buttons=False)
        w.mediaButtonClicked.assert_called_once_with()
        w.playVideo.assert_not_called()

    def test_the_modern2027_theme_resumes_and_restarts(self):
        self.clicked(305, resume_buttons=True).playVideo.assert_called_once_with(resume=True)
        self.clicked(307, resume_buttons=True).playVideo.assert_called_once_with(resume=False)
