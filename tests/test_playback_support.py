"""Playback support describes local reports without changing playback."""

from unittest import mock
from kodienv import ENV

ENV.abort_requested = True
from lib.windows import playback_support as panel
from .base import KodiTestCase


class SupportTest(KodiTestCase):
    def test_the_settings_dump_at_startup_lists_the_panel(self):
        from lib import util

        # debug logging + "dump config" (main.py): every setting that isn't per user is read with get(as_code=True)
        with mock.patch.object(util, 'xbmcvfs') as vfs:
            vfs.File.side_effect = OSError
            util.dumpSettings()

    def test_the_settings_dump_leaves_correction_text_out_of_the_log(self):
        from lib import util

        panel.util.setSetting('client.ID', 'device')
        panel.correct('hdr', 'PrivateNote')
        data = '<setting id="xml_cache.mpaResources">x</setting><setting id="%s">y</setting>' % panel.device_key()
        with mock.patch.object(util, 'xbmcvfs') as vfs, mock.patch.object(util, 'DEBUG_LOG') as log:
            vfs.File.return_value.read.return_value = data
            util.dumpSettings()
        self.assertTrue(log.called)
        self.assertNotIn('PrivateNote', ' '.join(str(arg) for call in log.call_args_list for arg in call.args))

    def test_missing_hdr_label_does_not_hide_audio_or_prevent_undo(self):
        with mock.patch.object(panel.xbmc, 'getInfoLabel', side_effect=RuntimeError), mock.patch.object(
            panel.util, 'rpc'
        ) as rpc, mock.patch.object(panel.dialog, 'showOptionsDialog') as show:
            rpc.Settings.GetSettings.return_value = {'settings': [{'id': 'audiooutput.ac3passthrough', 'value': True}]}
            panel.correct('hdr', 'HDR10')
            panel.PlaybackSupport().edit()
            rows = dict((row[0], row[1]) for row in show.call_args.args[1])
            self.assertEqual(rows['hdr'][1], 'Corrected - HDR10')
            self.assertEqual(rows['ac3passthrough'][1], 'Configured - On')
            choose = show.call_args.kwargs['on_choice']
            show.return_value = None
            unchanged, index = choose('hdr')
            self.assertEqual(unchanged[index][1], rows['hdr'])
            show.return_value = 'reset'
            reset, index = choose('hdr')
            self.assertEqual(reset[index][1][1], 'Unknown')

    def test_reports_do_not_certify_a_signal_path(self):
        with mock.patch.object(panel.xbmc, 'getInfoLabel', return_value='HDR10, HLG') as label, mock.patch.object(
            panel.util, 'rpc'
        ) as rpc:
            rpc.Settings.GetSettings.return_value = {
                'settings': [
                    {'id': 'audiooutput.passthrough', 'value': False},
                    {'id': 'audiooutput.truehdpassthrough', 'value': True},
                    {'id': 'audiooutput.channels', 'value': 2, 'options': [{'value': 2, 'label': '2.0'}]},
                ]
            }
            facts = panel.facts()
            label.assert_called_once_with('System.SupportedHDRTypes')
            self.assertEqual(facts['hdr'], 'Reported - HDR10, HLG')
            self.assertEqual(facts['channels'], 'Configured - 2.0')
            self.assertEqual(facts['passthrough'], 'Configured - Off')
            self.assertEqual(facts['truehdpassthrough'], 'Configured - On')
            self.assertEqual(facts['dtshdpassthrough'], 'Unknown')
            rpc.Settings.SetSettingValue.assert_not_called()

    def test_absent_reports_and_device_specific_corrections(self):
        with mock.patch.object(panel.xbmc, 'getInfoLabel', return_value=''), mock.patch.object(
            panel.util, 'rpc'
        ) as rpc:
            rpc.Settings.GetSettings.side_effect = RuntimeError
            panel.util.setSetting('client.ID', 'first')
            self.assertEqual(set(panel.facts().values()), {'Unknown'})
            panel.correct('hdr', 'HLG')
            self.assertEqual(panel.facts()['hdr'], 'Corrected - HLG')
            panel.util.setSetting('client.ID', 'second')
            self.assertEqual(panel.facts()['hdr'], 'Unknown')
            panel.util.setSetting('client.ID', 'first')
            panel.correct('hdr', '')
            self.assertEqual(panel.facts()['hdr'], 'Unknown')
            rpc.Settings.SetSettingValue.assert_not_called()
