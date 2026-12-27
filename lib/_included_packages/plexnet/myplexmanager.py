from __future__ import absolute_import
import ast
from xml.etree import ElementTree
import six.moves.urllib.request, six.moves.urllib.parse, six.moves.urllib.error

from . import plexapp
from . import plexconnection
from . import plexserver
from . import myplexrequest
from . import callback
from . import util


class MyPlexManager(object):
    gotResources = False

    def __init__(self):
        self.gotResources = False

    def publish(self):
        util.LOG('MyPlexManager().publish() - NOT IMPLEMENTED')
        return  # TODO: ----------------------------------------------------------------------------------------------------------------------------- IMPLEMENT?
        request = myplexrequest.MyPlexRequest("/devices/" + util.INTERFACE.getGlobal("clientIdentifier"))
        context = request.createRequestContext("publish")

        addrs = util.INTERFACE.getGlobal("roDeviceInfo").getIPAddrs()

        for iface in addrs:
            request.addParam(six.moves.urllib.parse.quote("Connection[][uri]"), "http://{0):8324".format(addrs[iface]))

        util.APP.startRequest(request, context, "_method=PUT")

    def refreshResources(self, force=False):
        util.LOG('MyPlexManager().refreshResources() - Force: {}', force)
        if force:
            plexapp.SERVERMANAGER.resetLastTest()

        request = myplexrequest.MyPlexRequest("/pms/resources")
        context = request.createRequestContext("resources", callback.Callable(self.onResourcesResponse),
                                               timeout=util.PLEXTV_TIMEOUT)
        context.requestToken = request.session.headers.get("X-Plex-Token")

        if plexapp.ACCOUNT.isSecure:
            request.addParam("includeHttps", "1")

        util.APP.startRequest(request, context)

    def onResourcesResponse(self, request, response, context):
        if context is not None and 'requestToken' in context and context.requestToken != plexapp.ACCOUNT.authToken:
            util.DEBUG_LOG("Ignoring stale plex.tv resources response after account change")
            return

        servers = []

        response.parseResponse()

        # Save the last successful response to cache
        if response.isSuccess() and response.event:
            # the text, not bytes: a setting holds bytes as their repr (cachedResources())
            util.INTERFACE.setRegistry("mpaResources", response.event.text, "xml_cache")
            util.DEBUG_LOG("Saved resources response to registry")
        elif (response.getStatus() in (401, 403) and not util.LOCAL_MODE
              and plexapp.ACCOUNT.authToken
              and getattr(context, 'requestToken', None) == plexapp.ACCOUNT.authToken
              and (not getattr(plexapp.ACCOUNT, 'isOffline', False)
                   or not plexapp.SERVERMANAGER.selectedServer)):
            # plex.tv rejected the saved token; sign out so Home prompts to sign in again instead of
            # looping on stale cached servers or "No Servers Found".
            util.WARN_LOG("Resources: plex.tv refused the token ({0}), signing out", response.getStatus())
            plexapp.ACCOUNT.signOut(True)
            return
        # Load the last successful response from cache
        else:
            data = cachedResources()
            if data is not None:
                response.parseFakeXMLResponse(data)
                util.DEBUG_LOG("Using cached resources")
            else:
                # No answer and nothing cached. Passing an empty list on would strip every plex.tv connection (and
                # its token) from the servers we already know, so keep them.
                util.WARN_LOG("No plex.tv resources (status {0}) and none cached, keeping known servers",
                              response.getStatus())
                plexapp.SERVERMANAGER.resourcesUnavailable()
                return

        if response.container:
            for resource in response.container:
                util.DEBUG_LOG(
                    "Parsed resource from plex.tv: type:{0} clientIdentifier:{1} name:{2} product:{3} provides:{4}".format(
                        resource.type,
                        resource.clientIdentifier,
                        resource.name.encode('utf-8'),
                        resource.product.encode('utf-8'),
                        resource.provides.encode('utf-8')
                    )
                )

                for conn in resource.connections:
                    util.DEBUG_LOG('  {0}', conn)

                if 'server' in resource.provides or resource.product == "Plex Media Server":
                    server = plexserver.createPlexServerForResource(resource)
                    util.DEBUG_LOG('  {0}', server)
                    servers.append(server)

            self.gotResources = True
        plexapp.SERVERMANAGER.updateFromConnectionType(servers, plexconnection.PlexConnection.SOURCE_MYPLEX)
        util.APP.trigger("loaded:myplex_servers", servers=servers, source="myplex")


def cachedResources():
    """The last good resources answer, parsed, or None when there's none or it doesn't parse. Builds before this one
    saved the answer's bytes, which a setting holds as their repr (b'<?xml ...'): decoded back here."""
    cached = util.INTERFACE.getRegistry("mpaResources", None, "xml_cache")
    if not cached:
        return None
    if cached[:2] in ("b'", 'b"'):
        try:
            cached = ast.literal_eval(cached).decode('utf-8')
        except (ValueError, SyntaxError, UnicodeDecodeError):
            return None
    try:
        return ElementTree.fromstring(cached)
    except ElementTree.ParseError as e:
        util.WARN_LOG("Cached resources don't parse: {0}", e)
        return None


MANAGER = MyPlexManager()
