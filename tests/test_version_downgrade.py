"""
Pendulum 2.0.6 and earlier read a saved file choice from playback_settings.json as a plain media ID, keep only that
file's "version" and "data", and know nothing of version_state.json. Going back to such a release must keep the
viewer's file, and a file picked while there must win after the upgrade back (tvstate-m25, tvstate-m23).
"""

import json
import os
import tempfile
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import versions, video  # noqa: E402

from lib import version_sources, version_state  # noqa: E402
from lib.playback_utils import PlaybackManager  # noqa: E402
from lib.windows import version_menu  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

# the per-item keys 2.0.6 maps through its ATTR_MAP: any other key raises KeyError there
OLD_KEYS = {'b', 'i', 'c', 'e', 'p', 'v', 's'}


def movie(server, rating_key='7', section='1'):
    node = ET.Element(
        'Video',
        type='movie',
        ratingKey=rating_key,
        key='/library/metadata/' + rating_key,
        title='Example',
        guid='plex://movie/7',
        librarySectionID=section,
    )
    for name in ('hd', 'uhd'):
        media = ET.SubElement(node, 'Media', id=name + rating_key)
        ET.SubElement(media, 'Part', id='part-' + name + rating_key, key='/parts/' + name + rating_key)
    return video.Movie(node, server=server)


class DowngradeTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.interface = ensure_plex_interface()
        self.server = mock.Mock(uuid='server-a', sourceType='plex')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, 'playback_settings.json')
        self.start()

    def start(self):
        """The add-on starting: the manager reads the file afresh."""
        manager = PlaybackManager.__new__(PlaybackManager)
        manager.dataPath = self.path
        manager.setServerUUID(self.server)
        manager.setUserID(mock.Mock(ID='viewer'), reallyChanged=True)
        manager._data = manager.load()
        patcher = mock.patch.object(self.interface, 'playbackManager', manager)
        patcher.start()
        self.addCleanup(patcher.stop)

    def stored(self):
        with open(self.path, encoding='utf-8') as fh:
            return json.load(fh)

    def entry(self, item):
        return self.stored()['data']['server-a']['viewer'].get(str(item.ratingKey), {})

    def old_release_plays(self, item):
        """2.0.6's forceMediaChoice(): the media whose ID equals the saved value, else the first file."""
        entry = self.entry(item)
        self.assertLessEqual(set(entry), OLD_KEYS)
        return next((media for media in item.media if media.id == entry.get('v')), item.media[0])

    def old_release_picks(self, item, media):
        """2.0.6 saves the plain media ID and writes back only "version" and "data"."""
        obj = self.stored()
        obj['data']['server-a']['viewer'].setdefault(str(item.ratingKey), {})['v'] = media.id
        with open(self.path, 'w', encoding='utf-8') as fh:
            json.dump({'version': obj['version'], 'data': obj['data']}, fh)

    def test_an_older_release_plays_the_file_picked_here(self):
        item = movie(self.server)
        self.assertTrue(versions.remember(item, item.media[1]))
        self.assertEqual(self.entry(item)['v'], 'uhd7')
        self.assertEqual(self.old_release_plays(movie(self.server)).id, 'uhd7')

    def test_the_picked_file_is_still_held_to_its_parts_after_a_restart(self):
        item = movie(self.server)
        versions.remember(item, item.media[1])
        self.start()
        self.assertEqual(
            versions.requested(movie(self.server)), {'media': 'uhd7', 'parts': ['part-uhd7'], 'provider': 'plex'}
        )

    def test_a_file_picked_on_an_older_release_wins_after_the_upgrade(self):
        item = movie(self.server)
        versions.remember(item, item.media[1])
        self.old_release_picks(item, item.media[0])
        self.start()
        self.assertEqual(versions.requested(movie(self.server)), {'media': 'hd7'})

    def test_a_file_identity_that_no_longer_names_the_saved_file_is_ignored(self):
        item = movie(self.server)
        versions.remember(item, item.media[1])
        obj = self.stored()
        obj['data']['server-a']['viewer']['7']['v'] = 'hd7'
        with open(self.path, 'w', encoding='utf-8') as fh:
            json.dump(obj, fh)
        self.start()
        self.assertEqual(versions.requested(movie(self.server)), {'media': 'hd7'})

    def test_a_choice_saved_in_the_development_format_is_rewritten_for_older_releases(self):
        with open(self.path, 'w', encoding='utf-8') as fh:
            json.dump(
                {
                    'version': 1,
                    'data': {
                        'server-a': {
                            'viewer': {
                                '7': {'v': {'media': 'uhd7', 'parts': ['part-uhd7'], 'provider': 'plex'}, 'b': True}
                            }
                        }
                    },
                },
                fh,
            )
        self.start()
        self.assertEqual(self.entry(movie(self.server)), {'v': 'uhd7', 'b': True})
        self.assertEqual(
            versions.requested(movie(self.server)), {'media': 'uhd7', 'parts': ['part-uhd7'], 'provider': 'plex'}
        )

    def cross_library_pick(self):
        """The viewer opens the film in library 1 and picks the 4K file of its copy in library 2."""
        origin, other = movie(self.server, '7', '1'), movie(self.server, '8', '2')
        source = next(s for s in version_sources.sources(other) if s.media is other.media[1])
        versions.remember(other, other.media[1])
        version_state.remember(source, True, origin=origin)
        return origin, source.edition_id

    def test_a_cross_library_choice_gives_way_to_a_file_picked_on_an_older_release(self):
        origin, edition = self.cross_library_pick()
        self.old_release_picks(origin, origin.media[0])
        self.start()
        opened = movie(self.server, '7', '1')
        self.assertEqual(version_state.saved(opened, edition), {})
        self.assertIsNone(version_menu.preferred_edition(opened, True))

    def test_a_cross_library_choice_still_applies_when_no_older_release_changed_anything(self):
        origin, edition = self.cross_library_pick()
        self.start()
        opened = movie(self.server, '7', '1')
        self.assertEqual(version_state.saved(opened, edition).get('media'), 'uhd8')
        self.assertEqual(version_menu.preferred_edition(opened, True), str(edition))
