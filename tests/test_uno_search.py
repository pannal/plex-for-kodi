"""
Search in the uno theme: its type buttons show once a search has found something it can show, whichever type is
chosen - a type with nothing for this query can still be changed (has.results).
"""

from types import SimpleNamespace
from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import search  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class V(str):
    def asInt(self):
        return int(self or 0)


def hub(kind, size):
    return SimpleNamespace(type=kind, size=V(str(size)), title=kind, items=[])


def dialog(section=''):
    win = search.SearchDialog.__new__(search.SearchDialog)
    win.props = {'search.section': section}
    win.setProperty = lambda key, value: win.props.__setitem__(key, value)
    win.getProperty = lambda key: win.props.get(key, '')
    win.hubControls = [mock.Mock() for _ in range(search.SearchDialog.SEARCH_HUB_COUNT)]
    win.opaqueBackground = mock.Mock()
    win.showHub = mock.Mock(return_value=2100)
    win.historyList = mock.Mock()
    return win


class HasResultsTest(KodiTestCase):
    def test_found_anything_it_can_show(self):
        win = dialog()
        win.showHubs([hub('movie', 3)])
        self.assertEqual(win.props['has.results'], '1')

    def test_even_when_the_chosen_type_has_none(self):
        win = dialog(section='show')
        win.showHubs([hub('movie', 3)])
        self.assertEqual((win.props['has.results'], win.props['no.results']), ('1', '1'))

    def test_nothing_or_nothing_it_can_show(self):
        win = dialog()
        win.showHubs([hub('movie', 0), hub('unknown.type', 4)])
        self.assertEqual(win.props['has.results'], '')
        win.props['has.results'] = '1'
        win.clearHubs()
        self.assertEqual(win.props['has.results'], '')
