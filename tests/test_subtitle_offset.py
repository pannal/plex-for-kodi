"""
Where Plex's embedded subtitle sits in Kodi's subtitle list (lib/player.py, SeekPlayerHandler.subtitleStreamOffset).
Kodi discovers subtitle files next to a mapped video and can append more during playback. The offset calculation
excludes labeled external tracks and infers the remaining external prefix. The expected embedded position wins when
language and forced flag agree. Other matches use title and default flag to distinguish tracks. The offset is kept
once found. Without a mapped path, on a transcode, or with no embedded subtitle, the offset is 0.
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib import player  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class Flag(str):
    def asBool(self):
        return self == '1'


def plex_sub(language, embedded=True, type_index=0, title='', default=False, forced=False, score=None):
    return SimpleNamespace(
        languageCode=language,
        embedded=embedded,
        typeIndex=type_index,
        title=title,
        default=Flag('1' if default else ''),
        forced=Flag('1' if forced else ''),
        score=score,
    )


def kodi_sub(index, language, name='', default=False, forced=False):
    return dict(index=index, language=language, name=name, isdefault=default, isforced=forced)


class OffsetTestCase(KodiTestCase):
    def setUp(self):
        super().setUp()
        self.kodi_subs, self.asked = [], 0
        rpc = SimpleNamespace(Player=SimpleNamespace(GetActivePlayers=self.active, GetProperties=self.properties))
        for target, name, value in (
            (player.kodijsonrpc, 'rpc', rpc),
            (player.util, 'MONITOR', SimpleNamespace(waitForAbort=lambda timeout=None: False)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        H = player.SeekPlayerHandler
        handler = self.handler = H.__new__(H)
        handler.mode, handler._subtitleStreamOffset = H.MODE_ABSOLUTE, None
        handler.player = SimpleNamespace(
            playerObject=SimpleNamespace(metadata=SimpleNamespace(isMapped=True)),
            video=SimpleNamespace(subtitleStreams=[]),
        )

    def active(self):
        return [{'playerid': 1}]

    def properties(self, playerid, properties):
        self.asked += 1
        return {'subtitles': self.kodi_subs}

    def offset(self, plex, kodi):
        self.handler.player.video.subtitleStreams = plex
        self.kodi_subs = kodi
        return self.handler.subtitleStreamOffset


class OffsetTest(OffsetTestCase):
    def test_past_the_external_subtitles_kodi_lists_first(self):
        found = self.offset(
            [plex_sub('eng', embedded=False), plex_sub('deu', type_index=0, title='German', default=True)],
            [kodi_sub(0, 'eng'), kodi_sub(1, 'ger', 'German', default=True)],
        )
        again = self.handler.subtitleStreamOffset

        self.assertEqual((found, again, self.asked), (1, 1, 1))

    def test_downloaded_subtitles_kodi_cant_see_dont_count(self):
        found = self.offset(
            [
                plex_sub('eng', embedded=False, score='90'),
                plex_sub('eng', embedded=False),
                plex_sub('fra', type_index=0),
            ],
            [kodi_sub(0, 'eng'), kodi_sub(1, 'fre')],
        )

        self.assertEqual(found, 1)

    def test_a_broken_two_letter_code_from_kodi_is_fixed(self):
        found = self.offset(
            [plex_sub('eng', embedded=False), plex_sub('eng', embedded=False), plex_sub('por', type_index=1)],
            [kodi_sub(0, 'eng'), kodi_sub(1, 'eng'), kodi_sub(2, 'eng'), kodi_sub(3, 'pt')],
        )

        self.assertEqual(found, 2)

    def test_flags_and_title_must_match_too(self):
        found = self.offset(
            [plex_sub('eng', embedded=False), plex_sub('spa', type_index=0, forced=True)],
            [kodi_sub(0, 'eng'), kodi_sub(1, 'spa'), kodi_sub(2, 'spa', forced=True)],
        )

        self.assertEqual(found, 2)

    def test_no_match_falls_back_to_external_count_difference(self):
        found = self.offset(
            [plex_sub('eng', embedded=False), plex_sub('ita', type_index=0)],
            [kodi_sub(0, 'eng'), kodi_sub(1, 'ger')],
        )

        self.assertEqual((found, self.handler._subtitleStreamOffset), (1, 1))

    def test_preceding_external_with_type_index_falls_back_without_overshooting(self):
        # plexnet._findStreams numbers typeIndex across external + embedded combined.
        for plex, expected in (
            ([plex_sub('eng', embedded=False, type_index=0), plex_sub('ita', type_index=1)], 0),
            (
                [
                    plex_sub('eng', embedded=False, score='90', type_index=0),
                    plex_sub('eng', embedded=False, type_index=1),
                    plex_sub('ita', type_index=2),
                ],
                -1,
            ),
        ):
            with self.subTest(expected=expected):
                self.setUp()
                found = self.offset(plex, [kodi_sub(0, 'eng'), kodi_sub(1, 'ger')])
                self.assertEqual((found, self.handler._subtitleStreamOffset), (expected, expected))

    def test_relaxed_match_allows_negative_offset_when_externals_precede_embedded(self):
        found = self.offset(
            [
                plex_sub('eng', embedded=False, score='90', type_index=0),
                plex_sub('hun', embedded=False, type_index=1),
                plex_sub('eng', type_index=2, title='English'),
            ],
            [kodi_sub(0, 'hu', '(External)'), kodi_sub(1, 'en', '')],
        )

        self.assertEqual(found, -1)

    def test_untagged_embedded_with_preceding_externals_accounts_for_type_index(self):
        found = self.offset(
            [
                plex_sub('eng', embedded=False, score='90', type_index=0),
                plex_sub('hun', embedded=False, type_index=1),
                plex_sub('', type_index=2),
            ],
            [kodi_sub(0, 'hu', '(External)'), kodi_sub(1, '')],
        )

        self.assertEqual((found, self.handler._subtitleStreamOffset), (-1, -1))

    def test_no_match_without_extra_external_subtitles_returns_zero(self):
        found = self.offset(
            [plex_sub('ita', type_index=0)],
            [kodi_sub(0, 'ger')],
        )

        self.assertEqual((found, self.handler._subtitleStreamOffset), (0, 0))

    def test_title_or_default_mismatch_still_skips_prepended_external(self):
        # Silo/Kodi repro: 0 is Hungarian (External), 1..3 are embedded English; title/default differ between server and Kodi.
        found = self.offset(
            [
                plex_sub('eng', type_index=0, title='English', default=False),
                plex_sub('eng', type_index=1, title='English SDH'),
                plex_sub('eng', type_index=2, title='English SDH'),
                plex_sub('hun', embedded=False, title='Hungarian'),
            ],
            [
                kodi_sub(0, 'hu', '(External)'),
                kodi_sub(1, 'en', '', default=True),
                kodi_sub(2, 'en', 'SDH'),
                kodi_sub(3, 'en', 'SDH'),
            ],
        )

        self.assertEqual(found, 1)

    def test_unreported_same_language_external_is_skipped_on_relaxed_match(self):
        found = self.offset(
            [
                plex_sub('eng', type_index=0, title='English'),
                plex_sub('eng', type_index=1, title='English SDH'),
            ],
            [
                kodi_sub(0, 'en', '(External)'),
                kodi_sub(1, 'en', ''),
                kodi_sub(2, 'en', 'SDH'),
            ],
        )

        self.assertEqual(found, 1)

    def test_unreported_external_with_identical_metadata_cannot_win_exact_match(self):
        found = self.offset(
            [plex_sub('eng', title='English')],
            [kodi_sub(0, 'eng', 'English'), kodi_sub(1, 'eng', 'English')],
        )

        self.assertEqual(found, 1)

    def test_later_exact_duplicate_does_not_displace_the_first_embedded_track(self):
        found = self.offset(
            [plex_sub('eng', title='English'), plex_sub('eng', type_index=1, title='English')],
            [kodi_sub(0, 'en', 'English', default=True), kodi_sub(1, 'en', 'English')],
        )

        self.assertEqual(found, 0)

    def test_appended_external_does_not_increase_the_prefix_on_fallback(self):
        with mock.patch.object(player.xbmc, 'getLocalizedString', return_value='(External)'):
            found = self.offset(
                [plex_sub('ita')],
                [kodi_sub(0, 'hu', '(External)'), kodi_sub(1, 'ger'), kodi_sub(2, 'eng', '(External)')],
            )

        self.assertEqual(found, 1)

    def test_bibliographic_server_language_code_matches_kodi(self):
        # Silo emits ISO 639-2/B codes such as 'fre' and 'ger'.
        found = self.offset(
            [plex_sub('fre', type_index=0), plex_sub('hun', embedded=False)],
            [kodi_sub(0, 'hu', '(External)'), kodi_sub(1, 'fre')],
        )

        self.assertEqual(found, 1)

    def test_extra_server_external_without_score_does_not_skip_embedded_track(self):
        # Server lists 2 externals (e.g. one downloaded in DB without a score), but Kodi only sees 1 on disk.
        found = self.offset(
            [
                plex_sub('eng', type_index=0, title='English'),
                plex_sub('eng', type_index=1, title='English SDH'),
                plex_sub('hun', embedded=False),
                plex_sub('fra', embedded=False),
            ],
            [
                kodi_sub(0, 'hu', '(External)'),
                kodi_sub(1, 'en', 'English'),
                kodi_sub(2, 'en', 'English SDH'),
            ],
        )

        self.assertEqual(found, 1)

    def test_no_embedded_subtitle_or_no_language(self):
        found = self.offset([plex_sub('eng', embedded=False), plex_sub('', type_index=0)], [kodi_sub(0, 'eng')])

        self.assertEqual((found, self.handler._subtitleStreamOffset), (0, 0))


class NoOffsetTest(OffsetTestCase):
    def test_kodi_not_ready_isnt_remembered(self):
        found = self.offset([plex_sub('deu')], [])

        self.assertEqual((found, self.handler._subtitleStreamOffset), (0, None))

    def test_unmapped_or_transcoded(self):
        plex, kodi = [plex_sub('eng', embedded=False), plex_sub('deu')], [kodi_sub(0, 'eng'), kodi_sub(1, 'ger')]
        for name, arrange in (
            ('not mapped', lambda: setattr(self.handler.player.playerObject.metadata, 'isMapped', False)),
            ('transcoded', lambda: setattr(self.handler, 'mode', player.SeekPlayerHandler.MODE_RELATIVE)),
        ):
            with self.subTest(name=name):
                self.setUp()
                arrange()

                self.assertEqual((self.offset(plex, kodi), self.asked), (0, 0))
