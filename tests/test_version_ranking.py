"""Automatic picks compare only enabled, trustworthy values and explain the first deciding criterion."""

from xml.etree import ElementTree as ET
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import video  # noqa: E402
from lib.windows import settings  # noqa: E402
from lib.version_sources import sources  # noqa: E402
from .base import KodiTestCase, ensure_plex_interface  # noqa: E402
from .test_version_sources import film  # noqa: E402


def source(key, resolution='1080', audio='aac', hdr='SDR', bitrate='100', codec='hevc', **extra):
    node = film(key)
    node[0].set('videoResolution', resolution)
    node[0].set('videoCodec', codec)
    part = node[0][0]
    ET.SubElement(part, 'Stream', id='1', streamType='1', videoRangeType=hdr, bitrate=bitrate, **extra)
    if audio:
        ET.SubElement(part, 'Stream', id='2', streamType='2', codec='truehd', languageCode='fra')
        ET.SubElement(part, 'Stream', id='3', streamType='2', codec=audio, languageCode='eng', selected='1')
    return sources(video.Movie(node))[0]


class RankingTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()

    def test_all_off_uses_server_selection_before_file_order(self):
        from lib.version_ranking import CRITERIA, rank
        from plexnet import versions

        node = film('a')
        node.append(film('b')[0])
        node[1].set('selected', '1')
        movie = video.Movie(node)
        choices = sources(movie)
        versions.select(movie, choices[0].media)
        winner, reason = rank(choices, {'disabled': list(CRITERIA)})
        self.assertEqual((winner.media.id, reason), ('media-b', 'Server default'))
        node[1][0].set('accessible', '0')
        available = sources(video.Movie(node))
        self.assertEqual([source.media.id for source in available], ['media-a'])
        node[1][0].set('accessible', '1')
        node[1][0].set('exists', '0')
        self.assertEqual([source.media.id for source in sources(video.Movie(node))], ['media-a'])

    def test_renamed_library_and_disabled_library_preference(self):
        from lib.version_ranking import rank

        prefs = {'order': ['library'], 'library': [['unavailable'], ['b'], ['a']]}
        other = source('a', '4k')
        for name in ('Old name', 'New name'):
            node = film('b')
            node.set('librarySectionTitle', name)
            node[0].set('videoResolution', '1080')
            renamed = sources(video.Movie(node))[0]
            self.assertEqual(rank([other, renamed], prefs), (renamed, 'Preferred library'))
            self.assertEqual(
                rank([other, renamed], dict(prefs, disabled=['library']), preferences=[{'library': 'b'}]),
                (other, 'Resolution'),
            )

    def test_silo_recommended_first_file_and_missing_resolution(self):
        from lib.version_ranking import rank
        from silonet import detail

        part = {
            'part_index': 1,
            'default_file_id': 'b',
            'versions': [{'file_id': 'a', 'resolution': '1080p'}, {'file_id': 'b'}],
        }
        variant = {'parts': [part], 'default_file_id': 'b'}
        data = {'type': 'movie', 'content_id': 'film', 'title': 'Movie', 'playback_variants': [variant]}
        server = mock.Mock(sourceType='silo', uuid='server')

        def choices():
            return sources(video.Movie(detail.detailElement(data), server=server))

        self.assertEqual([s.media.id for s in choices()], ['b', 'a'])
        self.assertEqual(rank(choices(), {})[0].media.id, 'b')
        part['versions'][1]['resolution'] = '720p'
        self.assertEqual(rank(choices(), {})[0].media.id, 'a')
        variant.pop('default_file_id')
        self.assertEqual(rank(choices(), {'disabled': ['resolution']})[0].media.id, 'b')
        data['user_data'] = {'last_file_id': 'a'}
        self.assertEqual(choices()[0].media.id, 'a')

    def test_priority_setting_uses_localized_label(self):
        from lib.windows import version_settings

        with mock.patch.dict(ENV.strings(), {35500: 'Priorität'}):
            labels = [control.label for control in version_settings.controls()]
        self.assertIn('Priorität', labels)

    def test_default_and_reversed_resolution_with_explanation(self):
        from lib.version_ranking import rank

        hd, uhd = source('a'), source('b', '4k')
        self.assertEqual(rank([hd, uhd], {}), (uhd, 'Resolution'))
        self.assertEqual(rank([hd, uhd], {'resolution': [['1080'], ['4k']]}), (hd, 'Resolution'))

    def test_switches_keep_their_order_when_disabled_then_enabled(self):
        from lib import version_ranking as ranking
        from plexnet import plexapp

        server = mock.Mock(uuid='one')
        with mock.patch.object(plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=server)):
            controls = {s.ID: s for s in settings.Settings()['versions'][1]}
            ranking.save(server, {'order': ['library', 'audio', 'resolution', 'hdr'], 'library': [['b']]})
            for name in ranking.CRITERIA:
                control = controls['versions_' + name]
                self.assertTrue(control.get())
                control.set(False)
                self.assertIn(name, ranking.read(server)['disabled'])
                control.set(True)
                self.assertEqual(ranking.order(ranking.read(server))[0], 'library')
            self.assertEqual(ranking.read(server)['library'], [['b']])
            controls['versions_search'].set(False)
            controls['versions_master'].set(False)
            self.assertFalse(ranking.enabled(server, 'movie'))
            controls['versions_master'].set(True)
            self.assertTrue(ranking.enabled(server, 'movie'))
            self.assertFalse(ranking.enabled(server, 'search'))

    def test_tied_library_order_and_hybrid_hdr(self):
        from lib.version_ranking import rank, values

        a = source('a', hdr='DOVIWithHDR10', DOVIProfile='8', DOVIBLCompatID='1')
        b = source('b', hdr='SDR')
        self.assertEqual(values(a, 'hdr'), ('dv81', 'HDR10'))
        prefs = {'order': ['library', 'hdr'], 'library': [['a', 'b']], 'hdr': [['SDR'], ['dv81']]}
        self.assertEqual(rank([a, b], prefs), (b, 'HDR format'))
        prefs['library'] = [['@opened'], ['b']]
        self.assertEqual(rank([a, b], prefs, origin='a'), (a, 'Preferred library'))

    def test_move_or_tie_a_value_and_reset(self):
        from lib.windows.version_settings import move

        groups = [['a', 'b'], ['c']]
        self.assertEqual(move(groups, 'b', 0), [['b'], ['a'], ['c']])
        self.assertEqual(move(groups, 'a', 1, tie=True), [['b'], ['c', 'a']])
        self.assertEqual(groups, [['a', 'b'], ['c']])

    def test_a_dragged_row_lands_on_the_rank_it_was_dropped_on(self):
        from lib.windows import version_settings

        class Act(object):
            def __init__(self, action_id, y):
                self.action_id, self.y = action_id, y

            def getId(self):
                return self.action_id

            def getAmount2(self):
                return self.y

            def __eq__(self, other):
                return self.action_id == other

        labels = {'4k': '4K', '1080': '1080p', '720': '720p', 'sd': 'SD'}
        for start, rows, expected in (
                # down two rows: onto 720p, tied with 1080p - not past SD
                (0, 2, [['1080', '720'], ['4k'], ['sd']]),
                # up from a tie onto 4K: above it
                (2, -2, [['720'], ['4k'], ['1080'], ['sd']]),
                # within its own rank: nothing moves
                (1, 1, [['4k'], ['1080', '720'], ['sd']])):
            with self.subTest(start=start, rows=rows):
                prefs = {'resolution': [['4k'], ['1080', '720'], ['sd']]}
                with mock.patch.object(version_settings.ranking, 'save'), \
                        mock.patch.object(version_settings.dialog, 'showOptionsDialog') as shown:
                    version_settings.edit_ranks(object(), prefs, 'resolution', 'Resolution', labels)
                win = version_settings.RankDialog.__new__(version_settings.RankDialog)
                # what RankDialog.__init__ keeps of the picker's arguments
                for name, value in shown.call_args.kwargs.items():
                    setattr(win, name, value)
                win.options = shown.call_args.args[1]
                win.optionsList = mock.Mock()
                win.optionsList.getSelectedPosition.return_value = start
                win.mouseYTrans = lambda y: y
                win.showOptions = mock.Mock()
                win.onAction(Act(version_settings.xbmcgui.ACTION_MOUSE_DRAG, 100))
                win.onAction(Act(getattr(version_settings.xbmcgui, 'ACTION_MOUSE_DRAG_END', 109),
                                 100 + rows * win.ROW_HEIGHT))
                self.assertEqual(prefs['resolution'], expected)

    def test_dts_x_in_every_spelling(self):
        from types import SimpleNamespace
        from lib.version_ranking import audio_format

        def stream(codec, profile='', title=''):
            return SimpleNamespace(codec=codec, profile=profile, title=title)

        # ffmpeg's profile names (libavcodec/profiles.c), which Jellyfin passes on
        for profile in ('DTS-HD MA + DTS:X', 'DTS-HD MA + DTS:X IMAX', 'dts:x', 'DTS-X', 'dtsx'):
            with self.subTest(profile=profile):
                self.assertEqual(audio_format(stream('dts', profile)), 'dtsx')
        self.assertEqual(audio_format(stream('dca', title='English DTS-X 7.1')), 'dtsx')
        self.assertEqual(audio_format(stream('dts', 'DTS-HD MA')), 'dtsma')
        self.assertEqual(audio_format(stream('dts', 'DTS', 'DTS XLL')), 'dca')

    def test_automatic_file_reaches_player_without_becoming_a_manual_choice(self):
        from plexnet import plexplayer, versions
        from lib.version_ranking import apply_automatic

        node = film('a')
        node[0].set('videoResolution', '1080')
        node.append(film('b')[0])
        node[1].set('videoResolution', '4k')
        item = video.Movie(node, server=mock.Mock(uuid='one'))
        apply_automatic(sources(item))
        self.assertEqual(plexplayer.PlexPlayer(item, forceUpdate=True).choice.part.id, 'file-b')
        self.assertIsNone(versions.requested(item))

    def test_disabled_resolution_ignores_season_preference(self):
        from lib.version_ranking import rank

        hd, uhd = source('a'), source('b', '4k')
        self.assertEqual(
            rank([hd, uhd], {'disabled': ['resolution']}, preferences=[{'resolution': '4k'}]), (hd, 'Server order')
        )

    def test_automatic_clears_the_previous_choice_without_clearing_ranking(self):
        from plexnet import versions
        from lib import version_ranking as ranking

        item = source('a').item
        item.server = mock.Mock(uuid='one')
        ranking.save(item.server, {'disabled': ['hdr']})
        versions.remember(item, item.media[0])
        self.assertIsNotNone(versions.requested(item))
        versions.clear(item)
        self.assertIsNone(versions.requested(item))
        self.assertEqual(ranking.read(item.server), {'disabled': ['hdr']})

    def test_disabled_audio_skips_both_preference_and_explanation(self):
        from lib.version_ranking import rank

        first, second = source('a', audio='aac'), source('b', audio='dts')
        prefs = {'audio': [['dca'], ['aac']]}
        self.assertEqual(rank([first, second], prefs), (second, 'Audio format'))
        prefs['disabled'] = ['audio']
        self.assertEqual(rank([first, second], prefs), (first, 'Server order'))

    def test_reset_preserves_grouping_and_different_profile_preferences(self):
        from lib import version_ranking as ranking
        from plexnet import plexapp, util

        server = mock.Mock(uuid='one')
        with (
            mock.patch.object(plexapp, 'SERVERMANAGER', mock.Mock(selectedServer=server)),
            mock.patch.object(util.INTERFACE, 'playbackManager', mock.Mock(_currentUserID='first')) as manager,
        ):
            ranking.save(server, {'ungrouped': ['home'], 'disabled': ['hdr']})
            manager._currentUserID = 'second'
            self.assertEqual(ranking.read(server), {})
            manager._currentUserID = 'first'
            controls = {s.ID: s for s in settings.Settings()['versions'][1]}
            controls['versions_edit_reset'].edit()
            self.assertEqual(ranking.read(server), {'ungrouped': ['home']})

    def test_unknown_audio_skips_that_comparison_and_dub_is_ignored(self):
        from lib.version_ranking import rank

        hd = source('a', audio='truehd')
        prefs = {'order': ['audio', 'resolution'], 'audio': [['truehd'], ['aac']]}
        self.assertEqual(rank([hd, source('b', '4k')], prefs), (hd, 'Audio format'))
        unknown = source('c', '4k', audio='')
        self.assertEqual(rank([hd, unknown], prefs), (unknown, 'Resolution'))

    def test_disabled_hdr_does_not_affect_bitrate_or_all_off_server_order(self):
        from lib.version_ranking import rank

        hd = source('a', hdr='HDR10')
        prefs = {'hdr': [['dv81'], ['HDR10']], 'disabled': ['hdr']}
        for value in ('SDR', 'DOVIWithHDR10'):
            other = source('b', hdr=value, bitrate='300', DOVIProfile='8', DOVIBLCompatID='1')
            self.assertEqual(rank([hd, other], prefs), (other, 'Video bitrate'))
            self.assertEqual(
                rank([hd, other], {'disabled': ['hdr', 'audio', 'resolution', 'library']}), (hd, 'Server order')
            )

    def test_rank_preferences_honor_inferred_audio_and_coverage_handles_unknown_quality(self):
        from lib import version_tv
        from lib.version_ranking import rank

        plain = source('a', audio='eac3')
        inferred = source('b', audio='eac3')
        stream = inferred.media.parts[0].getSelectedStreamOfType(2)
        stream.translateAudioCodec = mock.Mock(return_value='EAC3 Atmos')
        winner, reason = rank([plain, inferred], {'inferred': True}, preferences=[{'audio': 'eac3atmos'}])
        self.assertEqual((winner, reason), (inferred, 'Audio format'))
        self.assertEqual(version_tv.coverage([plain.item], '8k'), '8k available for 0 of 1 episodes')
