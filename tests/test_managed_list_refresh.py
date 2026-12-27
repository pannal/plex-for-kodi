"""
Refreshing a managed list (kodigui.ManagedControlList.replaceItems(), which Home runs for a row on every hub update)
puts new managed items over the list items already in the control. Every ListItem write takes Kodi's GUI lock, so a
list item gets only the fields its new item changes: the managed item it showed until then mirrors what it holds.
"""

from kodienv import ENV

ENV.abort_requested = True
from lib.windows import kodigui  # noqa: E402

from .base import KodiTestCase  # noqa: E402


class NativeList(object):
    """Kodi's list control, as far as ManagedControlList uses it: its list items, and every write to one."""

    def __init__(self):
        self.items, self.writes, self.selected, self.gone = [], [], 0, set()

    def addItem(self, item):
        self.items.append(item)

    def addItems(self, items):
        self.items.extend(items)

    def removeItem(self, idx):
        del self.items[idx]

    def size(self):
        return len(self.items)

    def reset(self):
        self.items = []

    def getSelectedPosition(self):
        return self.selected

    def selectItem(self, pos):
        self.selected = pos

    def getListItem(self, idx):
        if idx in self.gone:
            raise RuntimeError('list item {0} is gone'.format(idx))
        return Written(self, idx)


class Written(object):
    """A list item from getListItem(), which records the writes made through it."""

    def __init__(self, owner, idx):
        self.owner, self.idx = owner, idx

    def __getattr__(self, name):
        attr = getattr(self.owner.items[self.idx], name)
        if not name.startswith('set'):
            return attr

        def write(*args):
            self.owner.writes.append((self.idx, name) + args)
            return attr(*args)
        return write


class Window(object):
    def __init__(self):
        self.native = NativeList()

    def getControl(self, control_id):
        return self.native


def spec(n=6, changes=None):
    """n of Home's tiles as their fields, with changes[i] over tile i's."""
    tiles = []
    for i in range(n):
        tile = dict(label='Title {0}'.format(i), label2='', thumb='http://art/{0}.jpg'.format(i), path='',
                    progress='', watched='', count=str(i + 1))
        tile.update((changes or {}).get(i, {}))
        tiles.append(tile)
    return tiles


def items(tiles):
    return [kodigui.ManagedListItem(t['label'], t['label2'], thumbnailImage=t['thumb'], path=t['path'],
                                    properties={'progress': t['progress'], 'watched': t['watched'],
                                                'unwatched.count': t['count']})
            for t in tiles]


def shown(native):
    """What each list item shows: label, label2, path, thumb, icon and the properties that are set."""
    return [(li.getLabel(), li.getLabel2(), li.getPath(), li.getArt('thumb'), li.getArt('icon'),
             {k: v for k, v in li._props.items() if v and k != '__ID__'}) for li in native.items]


def expected(tiles, indexed):
    """indexed: with the index property, which a refresh sets and a list's first items (addItems()) don't get."""
    out = []
    for i, t in enumerate(tiles):
        props = {'progress': t['progress'], 'watched': t['watched'], 'unwatched.count': t['count'],
                 'index': str(i) if indexed else ''}
        out.append((t['label'], t['label2'], t['path'], t['thumb'], '', {k: v for k, v in props.items() if v}))
    return out


class ReplaceItemsTest(KodiTestCase):
    def setUp(self):
        self.win = Window()
        self.list = kodigui.ManagedControlList(self.win, 101, 6)
        self.native = self.win.native

    def show(self, tiles):
        """Shows the row as Home does (replaceItems(), first or not): the writes it made."""
        del self.native.writes[:]
        indexed = bool(self.list.items)
        self.assertTrue(self.list.replaceItems(items(tiles)))
        self.assertEqual(shown(self.native), expected(tiles, indexed))
        return self.native.writes

    def shownAndRefreshed(self, tiles):
        """Shows the row and refreshes it once, as Home's first hub update does: which writes the index property
        only."""
        self.show(tiles)
        self.assertEqual(self.show(tiles), [(i, 'setProperty', 'index', str(i)) for i in range(len(tiles))])

    def test_an_unchanged_row_writes_nothing(self):
        self.shownAndRefreshed(spec())
        self.list.selectItem(3)
        self.assertEqual(self.show(spec()), [])
        self.assertEqual(self.show(spec()), [])
        self.assertEqual(self.native.selected, 3)

    def test_replacing_a_paging_marker_clears_its_flags_on_the_native_item(self):
        self.list.addItems([kodigui.ManagedListItem('Loading', properties={'is.end': '1', 'is.updating': '1'})])
        self.list.replaceItem(0, kodigui.ManagedListItem('Next movie'))
        tile = self.native.items[0]
        self.assertEqual(tile.getLabel(), 'Next movie')
        self.assertFalse(tile.getProperty('is.end'))
        self.assertFalse(tile.getProperty('is.updating'))
        self.assertEqual(self.native.writes[0], (0, 'setLabel', 'Next movie'))
        self.assertEqual(len(self.native.writes), 3)

    def test_only_the_fields_that_changed_are_written(self):
        self.shownAndRefreshed(spec(changes={4: {'watched': '1'}}))
        writes = self.show(spec(changes={1: {'progress': 'progress/40.png'}, 2: {'thumb': ''},
                                         3: {'label': 'Retitled', 'label2': 'S1 E2'}}))
        self.assertEqual(sorted(writes), [
            (1, 'setProperty', 'progress', 'progress/40.png'),
            (2, 'setArt', {'thumb': ''}),
            (3, 'setLabel', 'Retitled'),
            (3, 'setLabel2', 'S1 E2'),
            (4, 'setProperty', 'watched', ''),
        ])

    def test_a_property_no_tile_has_any_more_is_cleared(self):
        self.shownAndRefreshed(spec(changes={0: {'progress': 'progress/10.png'}}))
        self.assertEqual(self.show(spec()), [(0, 'setProperty', 'progress', '')])

    def test_reordered_tiles_show_in_their_new_places(self):
        tiles = spec()
        self.show(tiles)
        self.show(list(reversed(tiles)))

    def test_a_longer_then_a_shorter_row(self):
        self.show(spec(4))
        self.show(spec(7, changes={5: {'progress': 'progress/90.png'}}))
        self.show(spec(2))
        self.assertEqual(self.native.size(), 2)

    def test_a_list_item_that_missed_its_update_gets_all_of_the_next(self):
        self.show(spec())
        changed = spec(changes={1: {'label': 'New', 'watched': '1', 'thumb': 'http://art/new.jpg'}})
        self.native.gone.add(1)
        self.list.replaceItems(items(changed))  # Kodi lost list item 1 for this one update
        self.native.gone.clear()
        self.show(changed)
