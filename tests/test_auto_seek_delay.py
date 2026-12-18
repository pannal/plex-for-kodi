"""
The auto-seek delay is a slider in steps of 0.1 seconds (resources/settings.xml), and is read as one: an int default
had it read as an int, so 1.5 seconds became 1 and anything under a second became 0.
"""

from kodienv import ENV

ENV.abort_requested = True
from lib import addonsettings  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class AutoSeekDelayTest(KodiTestCase):
    def test_tenths_of_a_second_are_kept(self):
        for stored, expected in (('1.5', 1.5), ('0.5', 0.5), ('2', 2.0)):
            ENV.settings['auto_seek_delay'] = stored
            self.assertEqual(addonsettings.AddonSettings().autoSeekDelay, expected, stored)

    def test_the_default_is_a_second(self):
        ENV.settings.pop('auto_seek_delay', None)
        self.assertEqual(addonsettings.AddonSettings().autoSeekDelay, 1.0)
