# coding=utf-8

from kodi_six import xbmc, xbmcgui
from lib import util
from .. import optionsdialog
from lib.i18n import T


class CommonMixin(object):
    @classmethod
    def isWatchedAction(cls, action):
        return action == xbmcgui.ACTION_NONE and action.getButtonCode() == 61527

    # Where Back retracts to from the extras rows: None for the button row (MAIN_BUTTON_GROUP_ID); Episodes names its
    # episode row.
    BACK_RETRACT_ID = None

    def retractFromExtras(self):
        """Back out of the extras rows without leaving the screen: focus BACK_RETRACT_ID (the button row unless the
        screen names another), clear on.extras (the rows slide back) and reset hub.focus. The header (group 200) isn't
        the target: the Modern (2027) theme leaves it with nothing focusable, so Kodi dropped focus there. False when the
        target isn't visible (Episodes' buttons under disable_playback, say): Back then goes on as usual. Decided by
        visibility, not by HasFocus afterwards: setFocusId() only queues the change, so that check always lost."""
        target_id = self.BACK_RETRACT_ID or self.MAIN_BUTTON_GROUP_ID
        if not xbmc.getCondVisibility('Control.IsVisible({0})'.format(target_id)):
            return False
        try:
            self.setFocusId(target_id)
        except (SystemError, RuntimeError):
            return False
        self.setProperty('on.extras', '')
        self.setProperty('hub.focus', '0')
        return True

    def backResetRows(self):
        """{control id: ManagedControlList} of the rows Back returns to their first item before anything else. Each
        screen lists its own; its main row (Show's seasons, Episodes' episodes) is left out: its selection is what the
        screen shows."""
        return {}

    def backToRowStartOrRetract(self):
        """The screens' handleBack(): a scrolled row goes back to its first item, then (unless fast back is on) the
        extras rows retract. False when neither applies, so Back leaves the screen."""
        row = self.backResetRows().get(self.getFocusId())
        if row:
            pos = row.getSelectedPos()
            if pos is not None and pos > 0:
                row.selectItem(0)
                return True
        # not from the row Back retracts to (Episodes' episode row is inside the extras group): Back leaves from there
        if not util.addonSettings.fastBack and self.getProperty('on.extras') \
                and self.getFocusId() != (self.BACK_RETRACT_ID or self.MAIN_BUTTON_GROUP_ID):
            return self.retractFromExtras()
        return False

    def toggleWatched(self, item, state=None, confirmed=False, **kw):
        """

        :param item:
        :param state: the state we want to set watched to
        :param kw:
        :return:
        """
        if state is None:
            state = not item.isFullyWatched

        if not confirmed and util.getSetting('home_confirm_actions') and item.TYPE in ('season', 'show'):
            if item.TYPE == 'season':
                title = u"{} - {}".format(item.parentTitle, item.title)
            else:
                title = item.title
            button = optionsdialog.show(
                T(32319, "Mark Played") if state else T(32318, "Mark Unplayed"),  title,
                T(32328, 'Yes'),
                T(32329, 'No'),
                dialog_props=getattr(self, "carriedProps", getattr(self, "dialogProps", None))
            )

            if button != 0:
                return

        util.DEBUG_LOG("Toggling watched for {} to: {}", item, state)
        state = bool(state)

        before = getattr(self, 'beforeWatchedChange', None)
        if before:
            before(item, state)
        is_video = item.TYPE in ('movie', 'episode', 'season', 'show')
        source = None
        if is_video:
            from lib import playback_sync, version_progress
            context = playback_sync.supersedeWrites(item)
            # the reload below can drop a chosen file that went offline: its cut keeps this history
            source = version_progress.chosen(item) if item.TYPE in ('movie', 'episode') else None

        accepted = item.markWatched(**kw) if state else item.markUnwatched(**kw)
        if accepted is False:
            # the server didn't take it (timeout, 503): no local history, or it would outlive the server's cursor
            return None
        if is_video:
            playback_sync.finishWatchChange(item, state, context, source)
        return state
