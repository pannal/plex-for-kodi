"""
The test stand-ins take string arguments as Kodi 22 does (xbmc/interfaces/swig/kodi_string.i): str as it is, None as
'' and bytes decoded (both deprecated there), anything else a TypeError - where Kodi 21 converted it with str(). So
every test also checks that the code hands Kodi strings.
"""

from kodienv import ENV

ENV.abort_requested = True
import xbmc  # noqa: E402
import xbmcgui  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Kodi22StringsTest(KodiTestCase):
    def test_a_number_for_a_string_is_a_type_error(self):
        item = xbmcgui.ListItem('label')
        for call in (lambda: item.setProperty('index', 4), lambda: item.setLabel(5),
                     lambda: item.setArt({'thumb': 1}), lambda: xbmcgui.ListItem(label2=2),
                     lambda: xbmcgui.Window(10000).setProperty('x', True), lambda: xbmc.executebuiltin(1)):
            with self.subTest(call=call), self.assertRaises(TypeError):
                call()

    def test_none_and_bytes_still_pass(self):
        item = xbmcgui.ListItem('label')
        item.setProperty('a', None)
        item.setProperty('b', b'text')
        self.assertEqual((item.getProperty('a'), item.getProperty('b')), ('', 'text'))
