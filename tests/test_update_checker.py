"""
The add-on's self-update loop (lib/update_checker.py, update_loop()), run by the service: it checks at start-up and
then every few hours, but never while something plays, while the add-on isn't up and in front, or while the device
sleeps. An update found is offered through the add-on (window properties both sides read); accepted, it is
downloaded, unpacked, installed and the add-on restarted - after asking, when the updater itself or the translation
changed and Kodi needs a restart. Declined or unanswered, nothing is downloaded and the offer stays for the menu's
Update, which installs it on the next pass. Switching the update source checks at once and allows a downgrade; a
failure notifies; turning automatic checks off ends the loop. The properties, Kodi, the clock and the updater are
stand-ins.
"""

import datetime
from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import update_checker  # noqa: E402
from lib.properties import IPCTimeoutException  # noqa: E402
from lib.settings_util import getSetting, setSetting  # noqa: E402

from .base import KodiTestCase  # noqa: E402

FOUND = '1.2.0'


class IPC:
    """The window properties the service and the add-on talk through; queued keys answer in turn."""

    def __init__(self):
        self.values = {'running': '1', 'started': '1', 'is_active': '1'}
        self.queued, self.sets = {}, []

    def get(self, key, consume=False, wait=False, **kwargs):
        if key in self.queued:
            value = self.queued[key].pop(0) if self.queued[key] else ''
        else:
            value = self.values.get(key, '')
            if consume:
                self.values.pop(key, None)
        if wait and not value:
            raise IPCTimeoutException('no answer')
        return value

    def set(self, key, value, wait=False, **kwargs):
        self.values[key] = value
        self.sets.append((key, value))

    def offered(self, key):
        return [value for k, value in self.sets if k == key and value]


class Monitor:
    """Kodi's monitor: the loop's end-of-pass waits count passes; Kodi quits after the last one."""

    def __init__(self, passes):
        self.passes, self.ticks, self.aborted, self.device_sleeping = passes, 0, False, False

    def abortRequested(self):
        return self.aborted

    def waitForAbort(self, timeout=None):
        if timeout and timeout >= 2.0:
            self.ticks += 1
            self.aborted = self.ticks >= self.passes
        return self.aborted


class Updater:
    def __init__(self, mode, branch, found, major=(), fail=None):
        self.mode, self.branch, self.found, self.major, self.fail = mode, branch, found, major, fail
        self.remote_version = self.remote_ref = None
        self.remote_changelog, self.is_downgrade = 'What changed', False
        self.archive_path = '/nonexistent/um4k-update.zip'
        self.calls = []

    def check(self, current_version, allow_downgrade=False):
        self.calls.append(('check', allow_downgrade))
        self.remote_version = self.found
        return self.found

    def get_ref(self):
        self.remote_ref = 'abc123'
        return self.remote_ref

    def download(self):
        self.calls.append('download')
        return '/nonexistent/um4k-update.zip'

    def unpack(self):
        self.calls.append('unpack')
        return '/nonexistent/unpacked'

    def get_major_changes(self):
        return list(self.major)

    def install(self, dir_loc):
        if self.fail:
            raise self.fail
        self.calls.append('install')
        return '/nonexistent/installed'

    def cleanup(self):
        self.calls.append('cleanup')


class UpdateLoopTestCase(KodiTestCase):
    found, major, fail = FOUND, (), None

    def setUp(self):
        super().setUp()
        self.ipc, self.updaters, self.playing = IPC(), [], False
        self.progress = mock.Mock()
        self.yesno = mock.Mock(return_value=True)
        for target, name, value in (
            (update_checker, 'getGlobalProperty', self.ipc.get),
            (update_checker, 'setGlobalProperty', self.ipc.set),
            (update_checker, 'waitForGPEmpty', lambda key, **kw: None),
            (update_checker, 'get_updater', lambda mode: lambda branch: self.updater(mode, branch)),
            (update_checker.xbmc, 'Player', lambda: SimpleNamespace(isPlaying=lambda: self.playing)),
            (update_checker.xbmcgui, 'DialogProgressBG', lambda: self.progress),
            (update_checker.xbmcgui, 'Dialog', lambda: SimpleNamespace(yesno=self.yesno)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def updater(self, mode, branch):
        made = Updater(mode, branch, self.found, self.major, self.fail)
        self.updaters.append(made)
        return made

    def run_loop(self, passes=1, answers=(), requested=()):
        self.ipc.queued['update_response'] = list(answers)
        if requested:
            self.ipc.queued['update_requested'] = list(requested)
        with mock.patch.object(update_checker, 'MONITOR', Monitor(passes)) as monitor:
            self.monitor = monitor
            return update_checker.update_loop()

    def calls(self):
        return [call for updater in self.updaters for call in updater.calls]


class OfferTest(UpdateLoopTestCase):
    def test_accepted_it_is_installed_and_the_addon_restarted(self):
        self.run_loop(answers=['commence'])

        self.assertEqual(self.calls(), [('check', False), 'download', 'unpack', 'install', 'cleanup'])
        for builtin in ('UpdateLocalAddons', 'ActivateWindow(Home)', 'RunScript(script.plexmod,0,0,1)'):
            self.assertTrue(ENV.builtin_called(builtin), builtin)
        self.assertEqual(
            (self.ipc.offered('notify_update'), self.ipc.offered('update_changelog')), ([FOUND], ['What changed'])
        )
        self.assertEqual((self.ipc.values['notify_update'], self.ipc.values['update_available']), ('', ''))
        self.progress.close.assert_called()
        self.yesno.assert_not_called()

    def test_the_check_is_remembered(self):
        self.run_loop(answers=['later'])

        self.assertGreater(getSetting('last_update_check', datetime.datetime.fromtimestamp(0)).year, 1970)
        self.assertTrue(self.ipc.values['last_update_check'])

    def test_declined_or_unanswered_nothing_is_downloaded_and_the_offer_stays(self):
        for answers in (['later'], []):
            with self.subTest(answers=answers):
                self.setUp()

                self.run_loop(answers=answers)

                self.assertEqual(self.calls(), [('check', False)])
                self.assertEqual((self.ipc.values['update_available'], self.ipc.values['notify_update']), (FOUND, ''))

    def test_the_menus_update_installs_what_was_declined(self):
        self.run_loop(passes=2, answers=['later', 'commence'], requested=['', '1'])

        self.assertEqual(self.calls(), [('check', False), 'download', 'unpack', 'install', 'cleanup'])

    def test_up_to_date_nothing_is_offered(self):
        self.found = None

        self.run_loop()

        self.assertEqual((self.calls(), self.ipc.offered('update_available')), ([('check', False)], []))


class WhenTest(UpdateLoopTestCase):
    def test_not_while_busy_or_asleep(self):
        cases = [
            ('playing', lambda monitor: setattr(self, 'playing', True)),
            ('the add-on is in the background', lambda monitor: self.ipc.values.update(is_active='')),
            ('the add-on is still starting', lambda monitor: self.ipc.values.update(waiting_for_start='1')),
            ('the device sleeps', lambda monitor: setattr(monitor, 'device_sleeping', True)),
        ]
        for name, arrange in cases:
            with self.subTest(name=name):
                self.setUp()
                monitor = Monitor(1)
                arrange(monitor)

                with mock.patch.object(update_checker, 'MONITOR', monitor):
                    update_checker.update_loop()

                self.assertEqual(self.calls(), [])

    def test_not_before_its_due(self):
        setSetting('last_update_check', datetime.datetime.now())
        setSetting('update_check_startup', False)

        self.run_loop()

        self.assertEqual(self.calls(), [])

    def test_turned_off_the_loop_ends(self):
        setSetting('auto_update_check', False)

        self.run_loop(passes=5, answers=['later'])

        self.assertEqual(self.monitor.ticks, 1)

    def test_switching_the_update_source_checks_at_once_allowing_a_downgrade(self):
        setSetting('update_check_startup', False)
        setSetting('last_update_check', datetime.datetime.now())
        self.ipc.queued['update_source_changed'] = ['stable']

        self.run_loop(answers=['later'])

        self.assertEqual([u.mode for u in self.updaters], ['repository', 'stable'])
        self.assertEqual(self.updaters[1].calls, [('check', True)])


class InstallTest(UpdateLoopTestCase):
    def test_an_updater_change_asks_before_starting_and_ends_the_loop(self):
        self.major, self.yesno.return_value = ('service',), False

        restart_needed = self.run_loop(passes=3, answers=['commence'])

        self.assertEqual((restart_needed, self.monitor.ticks), (True, 0))
        self.yesno.assert_called_once()
        self.assertFalse(ENV.builtin_called('RunScript('))

    def test_a_translation_change_asks_and_starts_when_told_to(self):
        self.major = ('language',)

        restart_needed = self.run_loop(answers=['commence'])

        self.assertIsNone(restart_needed)
        self.yesno.assert_called_once()
        self.assertTrue(ENV.builtin_called('RunScript(script.plexmod,0,0,1)'))

    def test_a_failed_update_says_so(self):
        self.fail = RuntimeError('disk full')

        self.run_loop(answers=['commence'])

        self.assertTrue(ENV.builtin_called('Update failed'))
        self.assertFalse(ENV.builtin_called('RunScript('))
        self.assertEqual((self.ipc.values['notify_update'], self.ipc.values['update_response']), ('', ''))
