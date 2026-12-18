# coding=utf-8
from __future__ import absolute_import

from plexnet.util import INTERFACE

from lib import providers
from lib.util import T
from . import dialog, dropdown


class PlaybackSettingsMixin(object):
    def playbackSettings(self, show, pos=None, bottom=False, anchor=None):
        manager = INTERFACE.playbackManager
        prefs = manager(show)
        hidden = providers.active().hiddenSettings
        labels = {key: T(label) for key, label in manager.transMap.items() if key not in hidden}
        current = {key: getattr(prefs, key) for key in labels}
        values = current.copy()
        heading = "{}: {}".format(T(32925, 'Playback Settings'), show.defaultTitle)

        def toggle(key):
            values[key] = not values[key]
            if values[key] and key == 'binge_mode':
                for other in values:
                    if other not in ('binge_mode', 'auto_sync'):
                        values[other] = False
            elif values[key] and key != 'auto_sync' and 'binge_mode' in values:
                values['binge_mode'] = False

        if pos is None:
            def rows():
                return [
                    (key, label, values[key], {'toggle': '1', 'checked': '1' if values[key] else ''})
                    for key, label in labels.items()
                ]

            def choose(key):
                toggle(key)
                return rows(), list(labels).index(key)

            dialog.showOptionsDialog(heading, rows(), on_choice=choose, non_playback=True, trim=False,
                                     anchor=anchor)
        else:
            def label(key):
                return "{}: {}".format(T(33507) if values[key] else T(33508), labels[key])

            def choose_dropdown(opts, mli):
                toggle(mli.dataSource['key'])
                for row in opts.items:
                    display = label(row.dataSource['key'])
                    row.setLabel(display)
                    row.dataSource['display'] = display

            options = [{'key': key, 'display': label(key)} for key in labels]
            dropdown.showDropdown(options, pos, pos_is_bottom=bottom, close_direction='left',
                                  set_dropdown_prop=True, header=heading, close_only_with_back=True,
                                  align_items='left', options_callback=choose_dropdown)

        if values != current:
            manager(show, kv_dict=values)
