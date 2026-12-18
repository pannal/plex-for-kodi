"""
Where Plex's embedded subtitle sits in Kodi's subtitle list (lib/player.py, SeekPlayerHandler.subtitleStreamOffset).
With a mapped path on direct play, Kodi finds the external subtitles next to the file itself and lists them before
the embedded ones, so Plex's subtitle index needs an offset to name the same stream to Kodi. The first embedded
subtitle with a language is looked up in Kodi's list after the external ones Plex also knows about (downloaded ones
Kodi can't see aside), matched on language (Kodi's bibliographic codes against Plex's terminological ones, a broken
two-letter code fixed up), default and forced flags and title; the offset is kept once found. Without a mapped path,
on a transcode, with no embedded subtitle or no match, the offset is 0.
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

    def test_no_match_no_offset(self):
        found = self.offset(
            [plex_sub('eng', embedded=False), plex_sub('ita', type_index=0)],
            [kodi_sub(0, 'eng'), kodi_sub(1, 'ger')],
        )

        self.assertEqual((found, self.handler._subtitleStreamOffset), (0, 0))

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
