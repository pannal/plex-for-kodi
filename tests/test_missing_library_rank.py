"""Moving a rank keeps the saved ranks of libraries that are missing from the server's list right now."""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import version_settings
from .base import KodiTestCase


class MissingLibraryRankTest(KodiTestCase):
    def edit(self, stored):
        prefs = {'library': stored}
        labels = {'a': 'A', 'b': 'B'}  # 'gone' is not in the server's list now
        with mock.patch.object(version_settings.ranking, 'save'), mock.patch.object(
            version_settings.dialog, 'showOptionsDialog'
        ) as shown:
            version_settings.edit_ranks(object(), prefs, 'library', 'Library', labels)
        return prefs, shown.call_args.kwargs['reorder']

    def test_a_missing_library_keeps_its_rank_when_another_moves(self):
        prefs, reorder = self.edit([['a'], ['gone'], ['b']])
        reorder('b', -1)
        self.assertIn('gone', [key for group in prefs['library'] for key in group])
        self.assertEqual([key for group in prefs['library'] for key in group if key != 'gone'], ['b', 'a'])

    def test_a_missing_library_stays_tied_with_its_rank_mate(self):
        prefs, reorder = self.edit([['a', 'gone'], ['b']])
        reorder('b', -1)
        self.assertEqual(prefs['library'], [['b'], ['a', 'gone']])
