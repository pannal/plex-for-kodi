"""
Stream Info on Jellyfin: the playing session as Plex's /status/sessions element (jellynet.streaminfo.sessionElement)
- direct play, remux (copy) and transcode, with each track's decision read from Jellyfin's TranscodingUrl parameters
and its TranscodeReasons in plain words - and which server addresses count as local.
"""

from types import SimpleNamespace

from jellynet import streaminfo

from .base import KodiTestCase
from .jellynet_items import audio_stream, make_server, media_source, video_stream

SOURCE = media_source('src', [video_stream(0), audio_stream(1, Codec='truehd'), audio_stream(2, Codec='ac3')])


def session(play_method='DirectPlay', url='http://jf/Videos/i/stream?static=true', **extra):
    values = dict(
        media_source=SOURCE,
        play_method=play_method,
        stream_url=url,
        media_source_id='src',
        audio_stream_index=1,
        subtitle_stream_index=None,
        container='mkv',
        item_id='item-1',
        play_session_id='play-1',
    )
    values.update(extra)
    return SimpleNamespace(**values)


def decisions(element):
    part = element.find('Media/Part')
    streams = {s.get('streamType'): s for s in part.findall('Stream')}
    return part, streams


class SessionElementTest(KodiTestCase):
    def test_direct_play(self):
        root = streaminfo.sessionElement(session())

        part, streams = decisions(root)
        self.assertEqual((root.get('ratingKey'), root.get('sessionKey')), ('item-1', 'play-1'))
        self.assertEqual((part.get('decision'), part.get('container')), ('directplay', None))
        self.assertEqual((streams['1'].get('id'), streams['1'].get('decision')), ('src:0', 'directplay'))
        self.assertEqual((streams['2'].get('id'), streams['2'].get('decision')), ('src:1', 'directplay'))
        self.assertNotIn('3', streams)

    def test_remux_copies_both_tracks(self):
        root = streaminfo.sessionElement(session('DirectStream', url='http://jf/videos/i/main.m3u8?x=1'))

        part, streams = decisions(root)
        self.assertEqual((part.get('decision'), part.get('container')), ('remux', 'hls'))
        self.assertEqual((streams['1'].get('decision'), streams['2'].get('decision')), ('copy', 'copy'))

    def test_a_full_transcode(self):
        url = (
            'http://jf/videos/i/master.m3u8?VideoCodec=h264,hevc&AudioCodec=aac&VideoBitrate=8000000'
            '&AudioBitrate=192000&AudioChannels=2&MaxWidth=1920&MaxHeight=1080&SubtitleMethod=Encode'
            '&TranscodeReasons=VideoCodecNotSupported,AudioCodecNotSupported,videocodecnotsupported'
        )
        root = streaminfo.sessionElement(session('Transcode', url=url, subtitle_stream_index=4))

        part, streams = decisions(root)
        self.assertEqual(
            (part.get('decision'), part.get('container'), part.get('decisionReason')),
            ('transcode', 'hls', 'video codec not supported, audio codec not supported'),
        )
        self.assertEqual(root.find('Media').get('videoResolution'), '1080')
        self.assertEqual(
            {k: streams['1'].get(k) for k in ('decision', 'codec', 'bitrate')},
            {'decision': 'transcode', 'codec': 'h264', 'bitrate': '8000'},
        )
        self.assertEqual(
            {k: streams['2'].get(k) for k in ('decision', 'codec', 'channels', 'bitrate')},
            {'decision': 'transcode', 'codec': 'aac', 'channels': '2', 'bitrate': '192'},
        )
        self.assertEqual(
            (streams['3'].get('id'), streams['3'].get('decision'), streams['3'].get('burn')), ('src:4', 'burn', '1')
        )

    def test_an_audio_only_transcode_copies_the_video(self):
        url = 'http://jf/videos/i/master.m3u8?AudioCodec=aac&TranscodeReasons=AudioCodecNotSupported'
        root = streaminfo.sessionElement(session('Transcode', url=url))

        _, streams = decisions(root)
        self.assertEqual((streams['1'].get('decision'), streams['2'].get('decision')), ('copy', 'transcode'))
        self.assertEqual(streams['2'].get('bitrate'), '?')

    def test_audio_with_nothing_changed_is_copied(self):
        url = 'http://jf/videos/i/stream.mkv?VideoCodec=h264&AudioCodec=truehd&TranscodeReasons=ContainerBitrateExceedsLimit'
        root = streaminfo.sessionElement(session('Transcode', url=url))

        part, streams = decisions(root)
        self.assertEqual(part.get('container'), 'mkv')
        self.assertEqual((streams['1'].get('decision'), streams['2'].get('decision')), ('transcode', 'copy'))

    def test_explicit_stream_ids_win(self):
        root = streaminfo.sessionElement(
            session(video_stream_id='v-id', audio_stream_id='a-id', audio_stream_index=None)
        )

        _, streams = decisions(root)
        self.assertEqual((streams['1'].get('id'), streams['2'].get('id')), ('v-id', 'a-id'))

    def test_no_audio_track_chosen(self):
        root = streaminfo.sessionElement(session(audio_stream_index=None, media_source=None))

        _, streams = decisions(root)
        self.assertEqual(sorted(streams), ['1'])

    def test_reasons_in_plain_words(self):
        cases = [
            ('VideoCodecNotSupported', 'video codec not supported'),
            ('DirectPlayError', 'direct play error'),
            ('AV1_Unsupported', 'av1 unsupported'),
            ('', ''),
            (None, ''),
        ]
        for reason, expected in cases:
            with self.subTest(reason=reason):
                self.assertEqual(streaminfo.format_transcode_reason(reason), expected)


class LocalAddressTest(KodiTestCase):
    def test_local_and_remote_addresses(self):
        cases = [
            ('http://localhost:8096', True),
            ('http://jellyfin.local:8096', True),
            ('http://127.0.0.1:8096', True),
            ('http://10.1.2.3', True),
            ('http://172.20.0.5', True),
            ('http://172.32.0.5', False),
            ('http://192.168.0.10:8096', True),
            ('http://169.254.3.4', True),
            ('http://[fd00::1]:8096', True),
            ('http://[fe80::1]:8096', True),
            ('http://[2001:db8::1]:8096', False),
            ('https://media.example.com', False),
            ('http://8.8.8.8', False),
            ('', False),
        ]
        for url, expected in cases:
            with self.subTest(url=url):
                self.assertEqual(streaminfo.is_local_url(url), expected)

    def test_the_servers_own_connection(self):
        server, _ = make_server()

        self.assertFalse(server.isLocalConnection())
        self.assertFalse(server.anyLANConnection)
