"""
plexnet's AttributeDict and util.cleanObjTokens (pannal/plex-for-kodi PR #322 by Snuffpig, issue #283): a multi-part
item links its parts' AttributeDicts (nextPart), and logging one masks the tokens in a copy of each part. On Python 3.10
and older, copying an AttributeDict looked its __getstate__ up through __getattr__, got None and called it, and the
playback failed ("ERROR: None"). A missing dunder must be missing (AttributeError); a missing plain attribute stays
None; copies, pickles and the masked log copy must work and leave the parts as they were.
"""

import copy
import pickle

from plexnet import simpleobjects
from plexnet import util as plexnetUtil

from .base import KodiTestCase


def parts():
    third = simpleobjects.AttributeDict(id=3, token='tok-3', key='/parts/3')
    second = simpleobjects.AttributeDict(id=2, token='tok-2', nextPart=third)
    first = simpleobjects.AttributeDict(id=1, token='tok-1', nextPart=second,
                                        streamUrls=['http://h:32400/a.mkv?X-Plex-Token=url-token'])
    return first, second, third


class AttributeDictCopyTest(KodiTestCase):
    def test_a_missing_dunder_is_missing_a_missing_attribute_is_none(self):
        item = simpleobjects.AttributeDict(title='Heat')
        for name in ('__deepcopy__', '__setstate__', '__getnewargs__', '__getnewargs_ex__'):
            with self.subTest(name):
                self.assertFalse(hasattr(item, name))
        self.assertIsNone(item.year)
        self.assertEqual(item.title, 'Heat')

    def test_copies_and_pickles_keep_it_an_attribute_dict(self):
        first, _, _ = parts()
        shallow = copy.copy(first)
        self.assertIsInstance(shallow, simpleobjects.AttributeDict)
        self.assertEqual(shallow, first)
        self.assertIsNot(shallow, first)
        self.assertEqual(copy.deepcopy(first), first)
        for protocol in range(pickle.HIGHEST_PROTOCOL + 1):
            with self.subTest(protocol=protocol):
                self.assertEqual(pickle.loads(pickle.dumps(first, protocol)), first)

    def test_the_masked_log_copy_of_linked_parts_hides_every_token_and_leaves_the_parts(self):
        first, second, third = parts()

        masked = plexnetUtil.cleanObjTokens(dict(first))

        for token in ('tok-1', 'tok-2', 'tok-3', 'url-token'):
            self.assertNotIn(token, repr(masked))
        self.assertEqual(masked['nextPart']['nextPart']['key'], '/parts/3')
        self.assertEqual((first.token, second.token, third.token), ('tok-1', 'tok-2', 'tok-3'))
        self.assertIs(first.nextPart, second)
