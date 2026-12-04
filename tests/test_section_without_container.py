"""
An item built straight off an element (an artist's popular tracks, before UM4K gave them the artist's container)
has no container: asking it for its library section's uuid, id, title or type answers nothing instead of raising
AttributeError. Ported from Plex Uno 56b865bc.
"""

from xml.etree import ElementTree

from kodienv import ENV

ENV.abort_requested = True
from plexnet import audio  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


class SectionWithoutContainerTest(KodiTestCase):
    def test_no_container_no_section_and_no_error(self):
        ensure_plex_interface()
        track = audio.Track(ElementTree.Element('Track', type='track', title='Song', key='/library/metadata/1'),
                            server=None)
        track.container = None
        self.assertFalse(track.getLibrarySectionUuid())
        self.assertFalse(track.getLibrarySectionId())
