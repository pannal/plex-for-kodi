"""Local playback information. Never feed these reports into file selection."""

import hashlib
import json

from kodi_six import xbmc, xbmcgui
from lib.i18n import T
from lib import util
from . import dialog

LABELS = {
    'hdr': T(35553, 'Display HDR'),
    'channels': T(35554, 'Audio channels'),
    'passthrough': T(35555, 'Allow passthrough'),
    'ac3passthrough': 'AC3',
    'eac3passthrough': 'EAC3',
    'dtspassthrough': 'DTS',
    'truehdpassthrough': 'TrueHD',
    'dtshdpassthrough': 'DTS-HD',
}

EXPLANATION = T(
    35567,
    'Original delivery sends the file unchanged. A remux changes the container. Server transcoding converts video or audio. Kodi can decode audio locally or pass it through to a receiver. The display may still convert video. Kodi reports cannot confirm Dolby Vision profiles, lossless audio output or the absence of conversion. Format switches require passthrough to be on.',
)


def device_key():
    device = util.getSetting('client.ID', '')
    return 'playback.support.' + hashlib.sha256(device.encode()).hexdigest()


def corrections():
    try:
        data = json.loads(util.getSetting(device_key(), '{}'))
        if isinstance(data, dict):
            return {k: v for k, v in data.items() if k in LABELS and isinstance(v, str) and v}
    except (TypeError, ValueError):
        pass
    return {}


def correct(key, value):
    data = corrections()
    if value:
        data[key] = value
    else:
        data.pop(key, None)
    util.setSetting(device_key(), json.dumps(data))


def audio_settings():
    try:
        response = util.rpc.Settings.GetSettings(filter={'section': 'system', 'category': 'audio'}, level='expert')
        return {row['id']: row for row in response['settings']}
    except Exception:
        return {}


def facts():
    try:
        hdr = xbmc.getInfoLabel('System.SupportedHDRTypes').strip()
    except Exception:
        hdr = ''
    result = dict.fromkeys(LABELS, T(35556, 'Unknown'))
    if hdr:
        result['hdr'] = T(35557, 'Reported - {}').format(hdr)
    settings = audio_settings()
    for key in LABELS:
        row = settings.get('audiooutput.' + key, {})
        value = row.get('value')
        if key == 'channels':
            options = row.get('options') or ()
            channels = {o.get('value'): o.get('label') for o in options if isinstance(o, dict)}
            label = channels.get(value) or (util.CHANNELMAPPING or {}).get(value)
            if label:
                result[key] = T(35558, 'Configured - {}').format(str(label))
        elif isinstance(value, bool):
            result[key] = T(35558, 'Configured - {}').format((T(35560, 'On') if value else T(35561, 'Off')))
    for key, correction in corrections().items():
        result[key] = T(35559, 'Corrected - {}').format(correction)
    return result


class PlaybackSupport:
    ID = 'playback_support'
    type = 'BUTTON'
    userAware = False
    label = T(35562, 'Playback support')
    desc = T(35563, 'Select a report to correct it on this device. Corrections only change this panel.')
    default = ''

    def should_show(self):
        return True

    def get(self, *args, **kwargs):
        """Nothing is stored: what util.dumpSettings() logs for this button."""
        return self.default

    def valueLabel(self):
        return ''

    def edit(self):
        from . import info, kodigui, settings

        modern = kodigui.themeShipsTemplates()
        picker_kwargs = (
            {'beside_sidebar': True, 'cls': settings.SettingsPickerDialog}
            if modern
            else {}
        )

        def rows():
            reports = facts()
            return [('help', T(35564, 'How playback works'))] + [
                (key, (name, reports[key]), False) for key, name in LABELS.items()
            ]

        def choose(key):
            if key == 'help':
                if modern:
                    info.showSummary(self.label, EXPLANATION)
                else:
                    xbmcgui.Dialog().textviewer(self.label, EXPLANATION)
                return rows(), 0
            options = [('reset', T(35565, 'Use Kodi value')), ('edit', T(35566, 'Correct on this device'))]
            action = dialog.showOptionsDialog(
                LABELS[key], options, non_playback=True, nested=True, **picker_kwargs
            )
            if action == 'reset':
                correct(key, '')
            elif action == 'edit':
                text = xbmcgui.Dialog().input(LABELS[key], defaultt=corrections().get(key, '')).strip()
                if text:
                    correct(key, text.replace('[', '(').replace(']', ')')[:80])
            return rows(), list(LABELS).index(key) + 1

        dialog.showOptionsDialog(
            self.label, rows(), non_playback=True, trim=False, on_choice=choose, **picker_kwargs
        )
