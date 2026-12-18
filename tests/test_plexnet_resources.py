"""
plex.tv's resources answer (the account's servers) is saved, so a start-up when plex.tv doesn't answer still finds
the servers. It's saved as text: a setting holds bytes as their repr (b'<?xml ...'), which no XML parser reads, and
older builds saved it that way - read back as text. A saved answer that doesn't parse counts as none.
"""

from unittest import mock

from kodienv import ENV

ENV.abort_requested = True
from plexnet import myplexmanager  # noqa: E402

from .base import KodiTestCase, ensure_plex_interface  # noqa: E402

XML = u'<?xml version="1.0"?><MediaContainer size="0"></MediaContainer>'


class Registry(object):
    def __init__(self, stored=None):
        self.stored = stored

    def getRegistry(self, reg, default=None, sec=None):
        return self.stored if reg == 'mpaResources' else default

    def setRegistry(self, reg, value, sec=None):
        self.stored = value


def answer(ok, text=XML):
    response = mock.MagicMock()
    response.isSuccess.return_value = ok
    response.event = mock.Mock(text=text) if ok else None
    response.container = None
    return response


class ResourcesCacheTest(KodiTestCase):
    def setUp(self):
        super(ResourcesCacheTest, self).setUp()
        ensure_plex_interface()
        for name in ('SERVERMANAGER', 'ACCOUNT'):
            patcher = mock.patch.object(myplexmanager.plexapp, name, mock.Mock(), create=True)
            patcher.start()
            self.addCleanup(patcher.stop)
        patcher = mock.patch.object(myplexmanager.util, 'APP', mock.Mock())
        patcher.start()
        self.addCleanup(patcher.stop)

    def respond(self, registry, response):
        with mock.patch.object(myplexmanager.util.INTERFACE, 'getRegistry', registry.getRegistry), \
                mock.patch.object(myplexmanager.util.INTERFACE, 'setRegistry', registry.setRegistry):
            myplexmanager.MyPlexManager().onResourcesResponse(None, response, None)

    def test_an_answer_is_saved_as_text(self):
        registry = Registry()
        self.respond(registry, answer(True))
        self.assertEqual(registry.stored, XML)

    def test_no_answer_reads_the_saved_text(self):
        response = answer(False)
        self.respond(Registry(XML), response)
        self.assertEqual(response.parseFakeXMLResponse.call_args[0][0].tag, 'MediaContainer')

    def test_no_answer_reads_an_answer_saved_as_bytes(self):
        response = answer(False)
        self.respond(Registry(str(XML.encode('utf-8'))), response)
        self.assertEqual(response.parseFakeXMLResponse.call_args[0][0].tag, 'MediaContainer')

    def test_a_saved_answer_that_does_not_parse_counts_as_none(self):
        response = answer(False)
        self.respond(Registry('not xml'), response)
        response.parseFakeXMLResponse.assert_not_called()
