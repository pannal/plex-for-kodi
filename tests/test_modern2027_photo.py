"""
The photo viewer in the Modern (2027) theme: the neutral colour panel behind the photo, where PM4K's own theme shows the photo
blurred over the screen.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import photos  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Date(str):
    def asDatetime(self, fmt):
        return '01 January 2020'


class PhotoBackgroundTest(KodiTestCase):
    def show(self, panel):
        win = photos.PhotoWindow.__new__(photos.PhotoWindow)
        win.started = True
        win._closing = False
        win.props = {}
        win.setProperty = lambda key, value: win.props.__setitem__(key, value)
        win.setRotation = mock.Mock()
        win.updateNowPlaying = mock.Mock()
        win.resetSlideshowTimeout = mock.Mock()
        win._hasPanel = panel
        part = SimpleNamespace(orientation='', file='/a.jpg')
        media = SimpleNamespace(model='', lens='', aperture='', exposure='', iso='', width='', height='',
                                container_='jpg', parts=[part])
        photo = SimpleNamespace(title='T', summary='', originallyAvailableAt=Date('2020-01-01'), media=[media])
        win._reallyShowPhoto(photo, '/photo', '/blurred')
        return win.props

    def test_the_modern2027_theme_no_blurred_photo(self):
        props = self.show(panel=True)
        self.assertEqual(props['photo'], '/photo')
        self.assertNotIn('background', props)

    def test_pm4ks_blurred_photo(self):
        self.assertEqual(self.show(panel=False)['background'], '/blurred')
