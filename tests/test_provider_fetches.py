from threading import Barrier, BrokenBarrierError
from unittest import mock
from xml.etree import ElementTree

from jellynet import home as jelly_home
from jellynet import library
from silonet import home as silo_home

from .base import KodiTestCase


def meet(barrier):
    try:
        barrier.wait(timeout=0.5)
    except BrokenBarrierError:
        raise AssertionError('Independent reads did not overlap') from None


class ProviderFetchTest(KodiTestCase):
    def test_jellyfin_letter_counts_overlap_and_keep_the_same_buckets(self):
        barrier = Barrier(2)
        client = mock.Mock()

        def get(path, params):
            letter = params.get('nameLessThan')
            if letter in ('A', 'B'):
                meet(barrier)
            return {'TotalRecordCount': 52 if letter is None else 2 * (ord(letter) - ord('A'))}

        client.get.side_effect = get
        cache = {}
        for _ in range(2):
            result = library.jumpBar(client, 'library', {}, section_type='movie', cache=cache)
            assert [(row.get('key'), row.get('size')) for row in result] == [
                (letter, '2') for letter in library.JUMP_LETTERS
            ]
        assert client.get.call_count == 27

    def test_jellyfin_home_reads_overlap_without_changing_the_preferred_order(self):
        barrier = Barrier(2)
        client = mock.Mock()

        def row(name):
            meet(barrier)
            return ElementTree.Element('Hub', {'title': name})

        with mock.patch.object(jelly_home, 'sectionOrder', return_value=['nextup', 'resume']), \
                mock.patch.object(jelly_home, '_nextUpHub', side_effect=lambda *_: row('Next Up')), \
                mock.patch.object(jelly_home, '_resumeHub', side_effect=lambda *_: row('Resume')):
            assert [hub.get('title') for hub in jelly_home.homeRows(client)] == ['Next Up', 'Resume']

    def test_silo_only_fetches_missing_rows_in_parallel_and_preserves_layout_order(self):
        barrier = Barrier(2)
        client = mock.Mock()
        rows = [
            {'id': '1', 'title': 'First', 'section_type': 'recent'},
            {'id': '2', 'title': 'Second', 'section_type': 'recent'},
            {'id': '3', 'title': 'Third', 'section_type': 'recent'},
        ]

        def request(method, path, params=None):
            if path.endswith('layout'):
                return {'sections': rows, 'included_sections': [{'id': '2', 'items': []}]}
            meet(barrier)
            return {'items': []}

        client.request.side_effect = request
        assert [hub.get('title') for hub in silo_home.homeRows(client, 10, None, {})] == [
            'First', 'Second', 'Third'
        ]
        assert client.request.call_count == 3
