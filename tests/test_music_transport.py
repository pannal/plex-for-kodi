"""
The music transport, ported from Plex Uno (17b97208, 511d49af, bc1d8157, 9809adc6):
- Next and Previous follow where the playing track sits (hasNext()/hasPrev()), not allowSkipNext/allowSkipPrev, which
  are position-independent: they stayed lit at both ends of a queue, and clicking got Kodi's "cannot find a next item"
  banner. At an end, only a windowed queue with more on the server, or repeat-all (which wraps both ways), has more.
- Repeat-all tells Kodi too, and every repeat change goes through Player.SetRepeat on the music player: setRepeat()
  only flags the queue, and PlayerControl(Repeat*) is dropped while Kodi's current playlist is none.
- With repeat-one on, Next and Previous lift it for the skip and put it back: Kodi applies it to skips too, so they
  only restarted the track.
- The buttons are worked out again after a repeat change.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import playqueue  # noqa: E402

from lib.windows import currentplaylist, musicplayer  # noqa: E402

from .base import KodiTestCase  # noqa: E402


def queue(position, size=3, repeat=False, windowed=False):
    pq = playqueue.PlayQueue.__new__(playqueue.PlayQueue)
    items = ['t{0}'.format(i) for i in range(size)]
    pq.items = lambda: items
    pq.current = lambda: items[position]
    pq.isRepeat = repeat
    pq.isRepeatOne = False
    pq.isWindowed = lambda: windowed
    pq.allowSkipNext = pq.allowSkipPrev = True
    return pq


class QueueEndsTest(KodiTestCase):
    def test_the_last_track_has_no_next_and_the_first_no_previous(self):
        self.assertTrue(queue(0).hasNext())
        self.assertFalse(queue(2).hasNext())
        self.assertFalse(queue(0).hasPrev())
        self.assertTrue(queue(1).hasPrev())

    def test_repeat_all_or_a_window_wraps_both_ways(self):
        for kwargs in ({'repeat': True}, {'windowed': True}):
            self.assertTrue(queue(2, **kwargs).hasNext(), kwargs)
            self.assertTrue(queue(0, **kwargs).hasPrev(), kwargs)


class RepeatTest(KodiTestCase):
    def cycle(self, cls, repeat_one, pq_repeat):
        win = cls.__new__(cls)
        win.updateProperties = mock.Mock()
        pq = mock.Mock(isRemote=True, isRepeat=pq_repeat)
        win.playlist = pq
        handler = mock.Mock(playQueue=pq)
        with mock.patch.object(currentplaylist.player, 'PLAYER', mock.Mock(handler=handler)), \
                mock.patch.object(currentplaylist.xbmc, 'getCondVisibility', return_value=repeat_one), \
                mock.patch.object(currentplaylist.kodijsonrpc.rpc.Player, 'SetRepeat', create=True) as setRepeat:
            win.repeatButtonClicked()
        win.updateProperties.assert_called_once_with()
        return [c[1]['repeat'] for c in setRepeat.call_args_list], pq

    def test_off_all_one_off_on_both_screens(self):
        for cls in (currentplaylist.CurrentPlaylistWindow, musicplayer.MusicPlayerWindow):
            modes, pq = self.cycle(cls, repeat_one=False, pq_repeat=False)
            self.assertEqual(modes, ['all'], cls)
            pq.setRepeat.assert_called_once_with(True)
            modes, pq = self.cycle(cls, repeat_one=False, pq_repeat=True)
            self.assertEqual(modes, ['one'], cls)
            modes, pq = self.cycle(cls, repeat_one=True, pq_repeat=False)
            self.assertEqual(modes, ['off'], cls)


class SkipTest(KodiTestCase):
    def test_a_skip_lifts_repeat_one_for_itself(self):
        win = currentplaylist.CurrentPlaylistWindow.__new__(currentplaylist.CurrentPlaylistWindow)
        calls = []
        with mock.patch.object(currentplaylist.xbmc, 'getCondVisibility', return_value=True), \
                mock.patch.object(currentplaylist.xbmc, 'executebuiltin', side_effect=calls.append), \
                mock.patch.object(currentplaylist.kodijsonrpc.rpc.Player, 'SetRepeat', create=True,
                                  side_effect=lambda **kw: calls.append(kw['repeat'])):
            win.playerSkip('Next')
        self.assertEqual(calls, ['off', 'PlayerControl(Next)', 'one'])
