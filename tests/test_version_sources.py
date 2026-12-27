"""Version discovery is bounded by the selected item, server and viewer."""

from unittest import mock
from xml.etree import ElementTree as ET

from kodienv import ENV

ENV.abort_requested = True
from plexnet import versions, video  # noqa: E402
from lib.windows import kodigui, preplay, version_menu  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402


def film(key, guid='plex://movie/a', edition=''):
    node = ET.Element(
        'Video',
        type='movie',
        ratingKey=key,
        key='/library/metadata/' + key,
        guid=guid,
        title='Example',
        editionTitle=edition,
        librarySectionID=key,
    )
    media = ET.SubElement(node, 'Media', id='media-' + key)
    ET.SubElement(media, 'Part', id='file-' + key)
    return node


def response(*nodes):
    root = ET.Element('MediaContainer', size=str(len(nodes)))
    root.extend(nodes)
    return root


class SourcesTest(KodiTestCase):
    def setUp(self):
        super().setUp()
        ensure_plex_interface()
        self.server = mock.Mock(uuid='one', sourceType='plex')

    def test_unknown_last_part_duration_preserves_known_total(self):
        from silonet import detail

        mov = {
            'type': 'movie',
            'content_id': 'movie1',
            'duration_seconds': 3700,
            'playback_variants': [
                {
                    'parts': [
                        {'part_index': 1, 'versions': [{'file_id': 'a', 'duration': 1800}]},
                        {'part_index': 2, 'versions': [{'file_id': 'b'}]},
                    ]
                }
            ],
        }
        node = detail.detailElement(mov)
        self.assertEqual(node.get('duration'), '3700000')
        self.assertNotEqual(node.find('Media').get('duration'), '1800000')
        del mov['duration_seconds']
        self.assertFalse(detail.detailElement(mov).get('duration'))

    def test_only_matching_ids_reach_the_detail_batch(self):
        from lib.version_sources import discover

        original = video.Movie(film('1'), server=self.server)
        self.server.query.side_effect = [
            response(film('1'), film('2', edition='Extended'), film('3', 'local://a')),
            response(film('2', edition='Extended')),
        ]
        result = discover(original)
        self.assertEqual(
            [(s.item.ratingKey, s.edition, s.parts) for s in result],
            [('1', '', ('file-1',)), ('2', 'Extended', ('file-2',))],
        )
        self.assertEqual(
            [call.args[0] for call in self.server.query.call_args_list], ['/library/all', '/library/metadata/2']
        )
        self.assertEqual(original.ratingKey, '1')

    def test_jellyfin_pages_skip_box_sets_and_conflicting_imdb_ids(self):
        from jellynet import detail
        from lib.version_sources import discover
        from .jellynet_items import jid, make_server, media_source, movie, page, view, video_stream

        first = movie(jid(1), MediaSources=[media_source('hd', [])])
        uhd = movie(jid(2), MediaSources=[media_source('uhd', [video_stream(VideoRangeType='HDR10Plus')])])
        conflict = movie(jid(3), ProviderIds={'Tmdb': '1', 'Imdb': 'tt888'})

        def items(params):
            if 'ids' in params:
                return page([uhd])
            return page([conflict] if not params['startIndex'] else [uhd], total=2)

        server, session = make_server({'GET /UserViews': page([view(jid(9), 'UHD', 'movies')]), 'GET /Items': items})
        original = video.Movie(detail.detailElement(first), server=server)
        found = discover(original)
        self.assertEqual([s.parts for s in found], [('hd',), ('uhd',)])
        self.assertEqual(found[1].library, 'UHD')
        self.assertEqual(found[1].media.parts[0].streams[0].videoRangeType, 'HDR10Plus')
        params = session.asked('GET /Items')
        self.assertEqual(params[0]['collapseBoxSetItems'], 'false')
        self.assertEqual(params[0]['enableUserData'], 'false')
        self.assertEqual(params[-1]['ids'], jid(2))
        discover(original)
        self.assertEqual(len([p for p in session.asked('GET /Items') if 'startIndex' in p]), 2)

    def test_silo_edition_key_groups_spelling_variants_only(self):
        from silonet import detail
        from lib import version_sources, version_ranking

        self.server.sourceType = 'silo'
        files = [
            {'file_id': '1', 'edition_key': 'dc', 'edition_raw': "Director's Cut"},
            {'file_id': '2', 'edition_key': 'dc', 'edition_raw': 'Directors Cut'},
            {'file_id': '3', 'edition_key': 'other', 'edition_raw': "Director's Cut"},
        ]
        node = detail.detailElement(dict(type='movie', content_id='m', title='Film', versions=files))
        item = video.Movie(node, server=self.server)
        eligible = version_ranking.current_edition(version_sources.sources(item), item)
        self.assertEqual([s.media.id for s in eligible], ['1', '2'])

    def test_silo_later_parts_are_never_independent_choices(self):
        from lib.version_sources import discover
        from silonet import detail

        self.server.sourceType = 'silo'
        first = {'file_id': '11', 'duration': 100}
        second = {'file_id': '22', 'duration': 90}
        variant = {
            'edition_key': 'cut',
            'edition_raw': 'Extended',
            'total_duration': 190,
            'parts': [{'part_index': 1, 'versions': [first]}, {'part_index': 2, 'versions': [second]}],
        }
        data = {
            'type': 'movie',
            'content_id': 'title',
            'title': 'Film',
            'versions': [first, second],
            'playback_variants': [variant],
        }
        found = discover(video.Movie(detail.detailElement(data), server=self.server))
        self.assertEqual([(s.parts, s.edition, s.library_id) for s in found], [(('11', '22'), 'Extended', '')])
        self.assertEqual(found[0].media.duration.asInt(), 190000)

    def test_failure_keeps_original_and_cancellation_discards_results(self):
        from lib.version_sources import Lookup

        original = video.Movie(film('1'), server=self.server)
        self.server.query.side_effect = TimeoutError
        lookup = Lookup(original)
        self.assertEqual([s.item for s in lookup.run()], [original])
        self.assertTrue(lookup.failed)
        self.assertEqual(Lookup(original, lambda: True).run(), [])

    def test_an_unanswered_search_or_batch_is_a_failure_not_no_copies(self):
        from lib.version_sources import Lookup

        # PlexServer.query() answers None for a timeout or a lost connection
        for answers in ([None], [response(film('1'), film('2')), None]):
            with self.subTest(answers=len(answers)):
                server = mock.Mock(uuid='one', sourceType='plex')
                server.query.side_effect = answers
                original = video.Movie(film('1'), server=server)
                lookup = Lookup(original)
                self.assertEqual([s.item for s in lookup.run()], [original])
                self.assertTrue(lookup.failed)

    def test_local_ids_do_not_trigger_cross_library_queries(self):
        from lib.version_sources import discover

        original = video.Movie(film('1', 'local://1'), server=self.server)
        self.assertEqual([s.item for s in discover(original)], [original])
        self.server.query.assert_not_called()

    def test_late_lookup_cannot_change_another_title_or_move_focus(self):
        first = video.Movie(film('1'), server=self.server)
        window = mock.Mock(video=first, _writeGuard=kodigui.WriteGuard())
        window.tasks = []
        version_menu.load(window)
        window.video = video.Movie(film('3'), server=self.server)
        window.postpone_simple.call_args.args[0]()
        window.setBoolProperty.assert_not_called()
        window.setFocusId.assert_not_called()
        self.server.query.assert_not_called()

    def test_choose_another_library_without_replacing_the_grid_item(self):
        first = video.Movie(film('1'), server=self.server)
        self.server.query.side_effect = [response(film('2')), response(film('2'))]
        window = mock.Mock(video=first, _writeGuard=kodigui.WriteGuard())
        window.tasks = []
        version_menu.load(window)
        window.postpone_simple.call_args.args[0]()
        window.setBoolProperty.assert_any_call('media.multiple', True)
        with mock.patch.object(version_menu, 'showOptionsDialog', return_value=1):
            preplay.PrePlayWindow.mediaButtonClicked(window)
        self.assertEqual(window.video.mediaChoice.part.id, 'file-2')
        self.assertEqual(first.ratingKey, '1')
        self.assertIsNone(first.mediaChoice)

    def test_jellyfin_episode_discovery_queries_matching_series_not_all_episodes(self):
        from jellynet import detail
        from lib.version_sources import discover
        from .jellynet_items import episode, jid, make_server, media_source, page, series, video_stream, view

        show_a = series(jid(10), Name='Show', ProviderIds={'Tvdb': '100'})
        show_b = series(jid(20), Name='Show', ProviderIds={'Tvdb': '100'})
        unrelated = series(jid(30), Name='Other', ProviderIds={'Tvdb': '999'})
        ep_a = episode(
            jid(11),
            jid(10),
            jid(12),
            1,
            ProviderIds={'Tvdb': '1001'},
            MediaSources=[media_source('hd', [video_stream(0)])],
        )
        ep_b = episode(
            jid(21),
            jid(20),
            jid(22),
            1,
            ProviderIds={'Tvdb': '1001'},
            MediaSources=[media_source('uhd', [video_stream(0)])],
        )

        def items(params):
            if 'ids' in params:
                return page([ep_b])
            if params.get('includeItemTypes') == 'Series':
                return page([show_a, unrelated] if params.get('parentId') == jid(1) else [show_b])
            if params.get('includeItemTypes') == 'Episode':
                if params.get('parentId') == jid(10):
                    return page([ep_a])
                if params.get('parentId') == jid(20):
                    return page([ep_b])
                raise AssertionError('Unexpected broad Episode scan: %r' % (params,))
            return page([])

        server, session = make_server(
            {
                'GET /UserViews': page([view(jid(1), 'TV HD', 'tvshows'), view(jid(2), 'TV UHD', 'tvshows')]),
                'GET /Items': items,
            }
        )
        original = video.Episode(detail.detailElement(ep_a), server=server)
        found = discover(original)
        self.assertEqual([s.parts for s in found], [('hd',), ('uhd',)])
        ep_scans = [p for p in session.asked('GET /Items') if p.get('includeItemTypes') == 'Episode' and 'ids' not in p]
        self.assertEqual({p['parentId'] for p in ep_scans}, {jid(10), jid(20)})

    def test_jellyfin_reuses_unchanged_libraries_when_a_new_one_appears(self):
        from jellynet import detail
        from lib.version_sources import discover
        from .jellynet_items import jid, make_server, media_source, movie, page, view

        libraries = [view(jid(9), 'HD', 'movies')]
        server, session = make_server({'GET /UserViews': lambda params: page(libraries), 'GET /Items': page([])})
        node = detail.detailElement(movie(jid(1), MediaSources=[media_source('hd', [])]))
        item = video.Movie(node, server=server)
        discover(item)
        libraries.append(view(jid(10), 'UHD', 'movies'))
        discover(item)
        self.assertEqual([q['parentId'] for q in session.asked('GET /Items')], [jid(9), jid(10)])

    def test_jellyfin_verifies_series_orders_before_combining_episode_files(self):
        from jellynet import detail
        from lib.version_sources import discover, same_series
        from .jellynet_items import episode, jid, make_server, media_source, page, series, view

        shows = [
            series(jid(i), ProviderIds={'Tvdb': '100'}, DisplayOrder=order) for i, order in ((10, 'Aired'), (20, 'Dvd'))
        ]
        episodes = [
            episode(
                jid(i + 1), jid(i), jid(i + 2), 1, ProviderIds={'Tvdb': '101'}, MediaSources=[media_source(str(i), [])]
            )
            for i in (10, 20)
        ]

        def items(params):
            if 'ids' in params:
                return page(episodes[1:])
            if params['includeItemTypes'] == 'Series':
                return page(shows)
            return page([row for row in episodes if row['SeriesId'] == params['parentId']])

        server, _ = make_server({'GET /UserViews': page([view(jid(1), 'TV', 'tvshows')]), 'GET /Items': items})
        original = video.Episode(detail.detailElement(episodes[0]), server=server)
        self.assertEqual(len(discover(original)), 1)
        self.assertFalse(same_series(*(video.Show(detail.detailElement(s), server=server) for s in shows)))

    def test_silo_null_part_index_and_library_title_hdr10plus(self):
        from lib.version_sources import discover
        from silonet import detail

        self.server.sourceType = 'silo'
        v = {
            'file_id': '42',
            'duration': 100,
            'library_id': 'lib-1',
            'library_title': '4K Vault',
            'video_tracks': [{'codec': 'hevc', 'video_range_type': 'HDR10Plus', 'hdr10_plus': True}],
        }
        data = {
            'type': 'movie',
            'content_id': 'film',
            'title': 'Film',
            'playback_variants': [{'parts': [{'part_index': None, 'versions': [v]}]}],
        }
        found = discover(video.Movie(detail.detailElement(data), server=self.server))
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].library, '4K Vault')
        stream = found[0].media.parts[0].streams[0]
        self.assertEqual(stream.videoRangeType, 'HDR10Plus')
        self.assertTrue(stream.HDR10PlusPresent.asBool())

    def test_plex_matches_caches_empty_results_and_multiple_titles(self):
        from lib.version_sources import plex_matches

        a = video.Movie(film('1', 'plex://movie/a'), server=self.server)
        b = video.Movie(film('2', 'plex://movie/b'), server=self.server)
        self.server.query.side_effect = [response(), response(film('2', 'plex://movie/b'))]
        self.assertEqual(plex_matches(a, lambda: False), [])
        self.assertEqual(plex_matches(b, lambda: False), ['2'])
        self.assertEqual(plex_matches(a, lambda: False), [])
        self.assertEqual(plex_matches(b, lambda: False), ['2'])
        self.assertEqual(self.server.query.call_count, 2)

    def test_cached_matches_are_kept_per_set_of_external_ids(self):
        from lib.version_sources import plex_matches

        movie = video.Movie(film('1', 'plex://movie/a'), server=self.server)
        self.server.query.side_effect = [response(), response(film('2', 'plex://movie/a'))]
        self.assertEqual(plex_matches(movie, lambda: False), [])
        movie.set('external_imdb', 'tt1')
        self.assertEqual(plex_matches(movie, lambda: False), ['2'])
        self.assertEqual(self.server.query.call_count, 2)

    def test_a_legacy_imdb_guid_matches_the_same_title_under_the_modern_agent(self):
        from lib.version_sources import external_ids, same_title

        legacy = video.Movie(film('1', 'com.plexapp.agents.imdb://tt0468569?lang=en'), server=self.server)
        modern = video.Movie(film('2', 'imdb://tt0468569'), server=self.server)
        other = video.Movie(film('3', 'imdb://tt0000001'), server=self.server)
        self.assertEqual(external_ids(legacy), {'imdb': 'tt0468569'})
        self.assertTrue(same_title(legacy, modern))
        self.assertFalse(same_title(legacy, other))

    def test_a_row_the_server_matched_by_external_id_reaches_the_detail_check(self):
        from lib.version_sources import discover

        def titled(key, guid, imdb):
            node = film(key, guid)
            ET.SubElement(node, 'Guid', id='imdb://' + imdb)
            return node

        original = video.Movie(titled('1', 'plex://movie/a', 'tt1'), server=self.server)
        # the listing's partial row has no child Guid entries, only its own agent GUID
        self.server.query.side_effect = [
            response(film('1', 'plex://movie/a'), film('2', 'plex://movie/b'), film('3', 'local://c')),
            response(titled('2', 'plex://movie/b', 'tt1')),
        ]
        self.assertEqual([s.item.ratingKey for s in discover(original)], ['1', '2'])
        self.assertEqual(self.server.query.call_args_list[1].args[0], '/library/metadata/2')

    def test_copies_of_conflicting_parent_shows_are_not_both_accepted(self):
        from lib.version_sources import verified_episodes

        def show(key, *ids):
            node = ET.Element('Directory', type='show', ratingKey=key, guid='plex://show/shared')
            for identifier in ids:
                ET.SubElement(node, 'Guid', id=identifier)
            return node

        def episode(key, show_key):
            node = film(key, 'plex://episode/e')
            node.set('type', 'episode')
            node.set('grandparentRatingKey', show_key)
            return video.Episode(node, server=self.server)

        self.server.query.return_value = response(
            show('1', 'tmdb://1'), show('2', 'tmdb://1', 'imdb://ttB'), show('3', 'tmdb://1', 'imdb://ttC')
        )
        item, b, c = episode('10', '1'), episode('20', '2'), episode('30', '3')
        # the shows share TMDb 1 with the opened one, but contradict each other on IMDb
        self.assertEqual(verified_episodes(item, [b, c], lambda: False), [b])

    def test_an_episode_needs_a_known_season_on_both_sides_to_be_a_copy(self):
        from lib.version_sources import same_episode

        def episode(key, **attrs):
            node = film(key, 'plex://episode/e')
            node.attrib.update(type='episode', grandparentGuid='plex://show/s', index='1', **attrs)
            return video.Episode(node, server=self.server)

        self.assertTrue(same_episode(episode('1', parentIndex='1'), episode('2', parentIndex='1')))
        self.assertFalse(same_episode(episode('1', parentIndex='1'), episode('2')))
        self.assertFalse(same_episode(episode('1'), episode('2', parentIndex='1')))
        self.assertFalse(same_episode(episode('1', parentIndex='1'), episode('2', parentIndex='2')))
        # specials are season 0 on both
        self.assertTrue(same_episode(episode('1', parentIndex='0'), episode('2', parentIndex='0')))
        self.assertFalse(same_episode(episode('1', parentIndex='0'), episode('2', parentIndex='1')))

    def test_lookup_caches_keep_only_their_newest_entries(self):
        cache = {}
        for key in range(70):
            versions.cache_put(cache, key, str(key))
        versions.cache_put(cache, 10, 'again')
        self.assertEqual(len(cache), 64)
        self.assertEqual(list(cache)[:2], [6, 7])
        self.assertEqual(list(cache.items())[-1], (10, 'again'))
