"""
A version choice the add-on couldn't write isn't reported as saved: the picker tells the viewer it holds for this
playback only and keeps the missing-file retry, and no title-level record claims a choice the item's own record
doesn't have.
"""

import os
import tempfile
from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import versions, video  # noqa: E402

from lib.playback_utils import PlaybackManager  # noqa: E402
from lib.windows import copies, kodigui, version_menu  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def movie(server, key='7'):
    node = ET.Element(
        'Video',
        type='movie',
        ratingKey=key,
        key='/library/metadata/' + key,
        title='Example',
        guid='plex://movie/7',
        librarySectionID='1',
    )
    for media_id in ('hd', 'uhd'):
        media = ET.SubElement(node, 'Media', id=media_id)
        ET.SubElement(media, 'Part', id='part-' + media_id, key='/parts/' + media_id)
    return video.Movie(node, server=server)


class SaveFailureTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.interface = ensure_plex_interface()
        self.server = mock.Mock(uuid='server-a', sourceType='plex')
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        manager = PlaybackManager.__new__(PlaybackManager)
        manager.dataPath = os.path.join(folder.name, 'settings.json')
        manager.setServerUUID(self.server)
        manager.setUserID(mock.Mock(ID='viewer'), reallyChanged=True)
        manager._data = manager.load()
        self.manager = manager
        patcher = mock.patch.object(self.interface, 'playbackManager', manager)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_an_unwritable_item_choice_is_not_reported_as_saved(self):
        # playback-m05, menu-m28
        from lib import playback_utils, version_state

        item = movie(self.server)
        with mock.patch.object(playback_utils.xbmcvfs, 'File', side_effect=OSError('read-only')):
            self.assertFalse(versions.remember(item, item.media[1]))
            copies.chooseVersion(item, item.media[1])
        self.assertEqual(version_state.saved(item, ''), {})

    def test_the_picker_says_so_and_keeps_the_retry_when_the_choice_is_not_saved(self):
        # menu-M16
        from lib import version_sources, version_state

        item = movie(self.server)
        choices = version_sources.sources(item)
        window = mock.Mock(
            video=item,
            versionOrigin=item,
            versionChoices=choices,
            versionLookup=version_sources.Lookup(item),
            versionPreferences=(),
            versionMissing=True,
            versionRow=None,
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
        )
        with (
            mock.patch.object(version_menu, 'showOptionsDialog', return_value=1),
            mock.patch.object(version_menu.ranking, 'enabled', return_value=True),
            mock.patch.object(version_state.os, 'replace', side_effect=OSError('read-only')),
            mock.patch.object(version_menu.util, 'showNotification') as notice,
        ):
            version_menu.choose(window)
        notice.assert_called_once()
        self.assertTrue(window.versionMissing)

    def test_a_replacement_that_could_not_be_saved_still_plays_this_time(self):
        # CodeRabbit on #109: ready() refused to play it while the saved file stayed missing
        from lib import version_sources, version_state

        item = movie(self.server)
        for picked, plays in ((1, True), (None, False)):
            with self.subTest(picked=picked):
                window = mock.Mock(
                    video=item,
                    versionOrigin=item,
                    versionChoices=version_sources.sources(item),
                    versionLookup=version_sources.Lookup(item),
                    versionPreferences=(),
                    versionMissing=True,
                    versionPending=False,
                    versionRow=None,
                    _writeGuard=kodigui.WriteGuard(),
                    tasks=[],
                )
                with (
                    mock.patch.object(version_menu, 'showOptionsDialog', return_value=picked),
                    mock.patch.object(version_menu.ranking, 'enabled', return_value=True),
                    mock.patch.object(version_state.os, 'replace', side_effect=OSError('read-only')),
                    mock.patch.object(version_menu.util, 'showNotification'),
                ):
                    self.assertIs(version_menu.ready(window), plays)
                # the saved file is still missing, so the next Play asks again
                self.assertTrue(window.versionMissing)

    def test_a_write_kodi_rejects_is_not_reported_as_saved(self):
        # CodeRabbit on #109: Kodi's File.write() returns False instead of raising
        from lib import playback_utils

        item = movie(self.server)
        handle = mock.Mock()
        handle.write.return_value = False
        with mock.patch.object(playback_utils.xbmcvfs, 'File', return_value=handle):
            self.assertFalse(versions.remember(item, item.media[1]))
        handle.close.assert_called_once_with()

    def written(self):
        """The item choices playback_settings.json holds: what the next start of Kodi reads."""
        fresh = PlaybackManager.__new__(PlaybackManager)
        fresh.dataPath = self.manager.dataPath
        fresh.setServerUUID(self.server)
        fresh.setUserID(mock.Mock(ID='viewer'), reallyChanged=True)
        fresh._data = fresh.load()
        return {key: fresh.mediaVersion(key) for key in ('7', '8')}

    def test_a_choice_that_could_not_be_written_is_not_saved_by_a_later_write(self):
        # CodeRabbit on #109: the settings kept the failed change in memory, and the next good write saved it
        from lib import playback_utils

        item, other = movie(self.server), movie(self.server, '8')
        with mock.patch.object(playback_utils.xbmcvfs, 'File', side_effect=OSError('read-only')):
            self.assertFalse(versions.remember(item, item.media[1]))
        self.assertTrue(versions.remember(other, other.media[1]))
        self.assertEqual(self.written(), {'7': '', '8': 'uhd'})
        # it still plays this time
        self.assertEqual(versions.requested(item)['media'], 'uhd')

    def test_a_choice_the_title_record_refused_is_not_left_in_the_items_settings(self):
        # CodeRabbit on #109: the item's own choice was written, so a restart kept the "this playback only" choice
        from lib import version_sources, version_state

        for where in ('picker', 'copies'):
            with self.subTest(where=where):
                item = movie(self.server)
                window = mock.Mock(
                    video=item,
                    versionOrigin=item,
                    versionChoices=version_sources.sources(item),
                    versionLookup=version_sources.Lookup(item),
                    versionPreferences=(),
                    versionMissing=False,
                    versionRow=None,
                    _writeGuard=kodigui.WriteGuard(),
                    tasks=[],
                )
                with (
                    mock.patch.object(version_menu, 'showOptionsDialog', return_value=1),
                    mock.patch.object(version_menu.ranking, 'enabled', return_value=True),
                    mock.patch.object(version_state.os, 'replace', side_effect=OSError('read-only')),
                    mock.patch.object(version_menu.util, 'showNotification') as notice,
                ):
                    if where == 'picker':
                        version_menu.choose(window)
                    else:
                        copies.chooseVersion(item, item.media[1])
                notice.assert_called_once()
                self.assertEqual(self.written()['7'], '')
                # it plays this time
                self.assertEqual(versions.requested(item)['media'], 'uhd')
                versions.forget_once()

    def test_automatic_the_title_record_refused_leaves_the_saved_file_in_place(self):
        # CodeRabbit on #109: Automatic cleared the item's saved file although the choice applied to this playback only
        from lib import version_sources, version_state

        item = movie(self.server)
        self.assertTrue(versions.remember(item, item.media[0]))
        window = mock.Mock(
            video=item,
            versionOrigin=item,
            versionChoices=version_sources.sources(item),
            versionLookup=version_sources.Lookup(item),
            versionPreferences=(),
            versionMissing=False,
            versionRow=None,
            _writeGuard=kodigui.WriteGuard(),
            tasks=[],
        )
        with (
            mock.patch.object(version_menu, 'showOptionsDialog', return_value='auto'),
            mock.patch.object(version_menu.ranking, 'enabled', return_value=True),
            mock.patch.object(version_state.os, 'replace', side_effect=OSError('read-only')),
            mock.patch.object(version_menu.util, 'showNotification') as notice,
        ):
            version_menu.choose(window)
        notice.assert_called_once()
        self.assertEqual(self.written()['7'], 'hd')
