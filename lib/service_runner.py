# coding=utf-8
import traceback

try:
    from importlib import reload
except ImportError:
    try:
        from imp import reload
    except ImportError:
        pass
        # python 2.7 has "reload" natively

from kodi_six import xbmc

import lib.update_checker as uc
import lib.kodi_util as ku
import lib.logging as lo

from lib.properties import getGlobalProperty, setGlobalProperty

MONITOR = xbmc.Monitor()

def main(restarting_service=False):
    service_started = getGlobalProperty(ku.SERVICE_STARTED_PROP)
    if service_started and not restarting_service:
        # Kodi restarts the service after installing either a repository update or a ZIP.
        running = getGlobalProperty('running.installation')
        if running and ku.INSTALLATION_ID and running != ku.INSTALLATION_ID:
            setGlobalProperty('replaced.installation', running)
        return

    lo.service_log('Started', realm="Service")
    setGlobalProperty(ku.SERVICE_STARTED_PROP, '1', wait=True)

    if ku.ADDON.getSetting('kiosk.mode') == 'true' and not service_started:
        ku.xbmc.log('script.plexmod: Starting from service (Kiosk Mode)', ku.xbmc.LOGINFO)
        kiosk = 2 if ku.ADDON.getSetting('kiosk.always') == 'true' else 1
        delay = ku.ADDON.getSetting('kiosk.delay') or "0"
        ku.xbmc.executebuiltin('RunScript({},{}{})'.format(ku.ADDON_ID, kiosk, ",{}".format(delay) if delay != "0" else ""))

    if not ku.FROM_KODI_REPOSITORY and ku.ADDON.getSetting('auto_update_check') != "false":
        while not MONITOR.abortRequested():
            # enter the update loop. if it exits positively, it wants to be reloaded
            setGlobalProperty(ku.SERVICE_VERSION_PROP, ku.ADDON.getAddonInfo('version'))
            try:
                loop_result = uc.update_loop()
            except Exception:
                # logged and started again, rather than ending the service thread for the session
                lo.service_log("Update loop crashed unexpectedly, restarting it", realm="Service")
                lo.service_log(traceback.format_exc(), realm="Service")
                if MONITOR.waitForAbort(5):
                    break
                continue

            if loop_result:
                lo.service_log("Reloading service due to code changes", realm="Service")
                reload(uc)
                reload(ku)
                reload(lo)

                # reload ADDON
                ku.ADDON = ku.xbmcaddon.Addon()
                return True

            else:
                # update loop didn't exit cleanly, break
                break
    lo.service_log("Exited", realm="Service")
