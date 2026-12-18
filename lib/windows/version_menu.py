"""Discover only the open title. Discard results when the user leaves it."""

from plexnet import versions, plexapp
from lib.i18n import T
from lib import util, version_sources, version_state, version_progress as progress, version_ranking as ranking
from .dialog import showOptionsDialog, optionGroup

_active = None
BUTTON = 326


def current():
    window = _active() if _active else None
    if window and not window._writeGuard.closed:
        lookup = window.versionLookup
        if lookup.scope == versions.scope(lookup.item):
            return window
    return None


def automatic(window, prefs):
    eligible = ranking.honored(ranking.current_edition(window.versionChoices, window.video), window.video)
    return ranking.rank(eligible, prefs, str(window.versionOrigin.get('librarySectionID')), window.versionPreferences)


def preferred_edition(item, across):
    """The edition the viewer last picked by hand, if any."""
    if not across:
        return None
    record = version_state.get(item, 'edition', version_state.title(item))
    if record.get('manual') and record.get('edition') is not None and not version_state.stale(record, item):
        return str(record['edition'])
    return None


def editions(choices, item, across):
    """The files to pick from and the edition whose saved choice applies.

    The edition the viewer last picked by hand outranks the opened file's own edition. When its files are gone
    its saved choice still applies, so Play asks for another file instead of silently playing the opened one."""
    wanted = preferred_edition(item, across)
    if wanted is not None:
        found = [source for source in choices if source.edition_id == wanted]
        if found:
            return found, wanted
    eligible = ranking.current_edition(choices, item)
    if eligible and wanted is not None and version_state.saved(item, wanted):
        return eligible, wanted
    return eligible, eligible[0].edition_id if eligible else None


def join(*labels):
    return ' \u2022 '.join(str(value) for value in labels if value)


def describe(source):
    audio = source.media.parts[0].getSelectedStreamOfType(2)
    codec = ranking.audio_format(audio)
    return join(
        source.library,
        ranking.RESOLUTIONS.get(ranking.resolution(source.media)),
        ' + '.join(ranking.HDR[v] for v in ranking.values(source, 'hdr')),
        ranking.AUDIO.get(codec, codec),
        audio and audio.getChannels(),
        audio and (audio.language or audio.languageCode),
        filename(source.media.get('sourceName')),
    ) or T(35532, 'File {}').format(source.media.id)


def filename(path):
    return str(path or '').partition('?')[0].replace('\\', '/').rsplit('/', 1)[-1]


def details(source):
    rate = source.media.bitrate.asInt()
    size = sum(p.size.asInt() for p in source.media.parts)
    return join(
        rate and '{:g} Mbps'.format(rate / 1000),
        size and '{:.1f} MB'.format(size / 1000000),
        source.media.videoCodec,
        filename(source.media.parts[0].file),
    )


def heading(source):
    # the opened item's own runtime: refresh() overwrites item.duration with the shown file's
    duration = source.media.duration.asInt() or vars(source.item).get('versionDuration') or source.item.duration.asInt()
    data = progress.timeline(source)
    offset = data['offset'] if data else source.item.viewOffset.asInt()
    count = data['count'] if data else source.item.viewCount.asInt()
    return join(
        source.edition or T(35533, 'Unlabelled'),
        duration and util.remainingTimeToShortText(duration),
        (
            T(35534, 'Resume at {}').format(util.remainingTimeToShortText(offset))
            if offset
            else T(35535, 'Watched')
            if count
            else ''
        ),
    )


def kept(saved, choice=True):
    """saved, and when a write failed (False), the viewer told: a version choice then holds for this playback only,
    another change isn't made."""
    if saved is False:
        if choice:
            util.showNotification(T(35600, "Couldn't save this version choice. It applies to this playback only."))
        else:
            util.showNotification(T(35601, "Couldn't save this change."))
    return saved is not False


def save(choice, manual, title, origin=None, cleared=()):
    """choice saved as its item's file (manual), or Automatic for the cleared items, then as the title's choice (title).
    Both are saved or neither: when a write fails, the items' saved files are put back and the choice holds for this
    playback only, as kept() says, after a restart too. False then."""
    items = [choice.item] if manual else list(cleared)
    states = versions.saved_states(items)
    if manual:
        saved = versions.remember(choice.item, choice.media)
    else:
        saved = all([versions.clear(item) for item in items])
    if saved and title:
        saved = version_state.remember(choice, manual, origin=origin)
    if not saved:
        if not versions.restore(states):
            util.LOG('Versions: the saved files could not be put back after a failed version choice')
        versions.hold(choice.item, choice.media)
    return saved


def selected(choices, item):
    return progress.active(choices, item)


def confirm_choice(proposed, choices, valid, restart=False):
    """A one-time resume must never change either saved selection."""
    if restart:
        # starting over was already chosen: no timeline to reconcile or confirm
        for choice in choices:
            vars(choice.item).pop('versionConfirmed', None)
        return proposed if valid() else None

    def ask(*args, **kwargs):
        answer = showOptionsDialog(*args, **kwargs)
        # a stale pick's answer must not change the shared item's resume state
        return answer if valid() else None

    choice = progress.confirm(proposed, choices, ask)
    if not choice or not valid():
        return None
    if choice is not proposed:
        versions.select_for_resume(choice.item, choice.media)
    return choice


def direct(item, restart=False):
    """A shortcut bypasses window initialization. Resolve before the normal resume decision."""
    if getattr(item, 'TYPE', None) not in ('movie', 'episode') or not version_state.can_store(item):
        return item
    if versions.provider(item.server) == 'silo' and item.server.pinnedFiles.get(str(item.ratingKey)):
        return item
    versions.begin_selection(item)
    across = ranking.enabled(item.server, item.TYPE)
    lookup = version_sources.Lookup(item)
    choices = lookup.run() if across else version_sources.sources(item)
    if lookup.stale():
        return None
    eligible, edition = editions(choices, item, across)
    if not eligible:
        return item
    progress.reconcile(choices)
    saved = version_state.saved(item, edition) if across else {}
    requested = versions.requested(item)
    if requested and not saved:
        saved = dict(requested, item=str(item.ratingKey))
    choice = version_state.match(eligible, saved) if saved else None
    if saved and not choice:
        index = showOptionsDialog(
            T(35541, 'Saved version unavailable. Choose another version'),
            [(i, describe(candidate)) for i, candidate in enumerate(eligible)],
            non_playback=True,
        )
        if index is None or lookup.stale():
            return None
        choice = confirm_choice(eligible[index], choices, lambda: not lookup.stale(), restart)
        if not choice:
            return None
        if choice is eligible[index]:
            kept(save(choice, True, across, origin=item))
        return prepared(choice)
    if not choice:
        preferences = ()
        if item.TYPE == 'episode':
            from lib import version_tv

            preferences = version_tv.preferences(item)
        ranked = ranking.honored(eligible, item)
        choice, _ = ranking.rank(ranked, ranking.read(item.server), ranking.opened_library(item), preferences)
    proposed = choice
    choice = confirm_choice(proposed, choices, lambda: not lookup.stale(), restart)
    if not choice:
        return None
    target = choice.item
    if choice is proposed:
        align(target, choice.media)
        target.versionScope = versions.scope(target)
        if not vars(target).get('resumeVersion'):
            target.automaticVersion = versions.identity(choice.media)
    return prepared(choice)


def align(item, media):
    """Make a resolved saved file the one this item plays, even when its own saved request names another file."""
    wanted = versions.requested(item)
    if wanted and versions.resolve(item, wanted) is not media:
        versions.select_for_resume(item, media)
    else:
        versions.select(item, media)


def prepared(choice):
    """Ready to play: version_tv.prepare() doesn't resolve (and ask) again."""
    target = choice.item
    if choice.media.duration.asInt():
        remember_runtime(target)
        target.set('duration', choice.media.duration)
    target.versionPrepared = versions.scope(target)
    return target


def remember_runtime(item):
    if 'versionDuration' not in vars(item):
        item.versionDuration = item.duration.asInt()


def refresh(window, source):
    item = window.video = source.item
    if item is not window.versionOrigin:
        # Next, Previous and a rebuilt queue still start from the title that was opened
        item.versionOpenedFrom = window.versionOrigin
    if source.media.duration.asInt():
        remember_runtime(item)
        item.set('duration', source.media.duration)
    row = window.versionRow
    if row is not None:
        row.dataSource = item
        window.setItemInfo(item, row)
        window.setUserItemInfo(row)
        window.setPostReloadItemInfo(item, row)
        window.setProgress(row)
    else:
        window.setInfo()


def show_button(window):
    target = window.versionRow if window.versionRow is not None else window
    target.setBoolProperty(
        'media.multiple', len(window.versionChoices) > 1 or window.versionLookup.failed or window.versionMissing
    )


def load(window, row=None, retry=False, same_visit=False):
    """same_visit: a lookup restarted on the page the viewer is on (a pick, Retry, a renamed edition, Play letting go)
    keeps that visit's one-time file and the runtime answer given for it."""
    global _active
    video = row.dataSource if row is not None else window.video
    if getattr(window, 'tasks', None) is None or getattr(video, 'TYPE', None) not in ('movie', 'episode'):
        return
    if row is not None:
        if window.fromWatchlist or not video.mediaChoice:
            return
        window.video = video
    guard = window._writeGuard
    active = getattr(plexapp.SERVERMANAGER, 'selectedServer', None)
    token = window.versionToken = object()
    window.versionDeferred = False
    ref = util.windowRef(window)

    def stale():
        target = ref() if ref else None
        return (
            guard.closed
            or (
                target is not None
                and (
                    target.video is not video
                    or target.versionToken is not token
                    or (row is not None and target.episodeListControl.getSelectedItem() is not row)
                )
            )
            or active is not getattr(plexapp.SERVERMANAGER, 'selectedServer', None)
        )

    if not same_visit:
        if vars(video).get('resumeVersion'):
            # the runtime question was answered for that one-time file (version_progress.confirm())
            vars(video).pop('versionConfirmed', None)
        versions.begin_selection(video)
    lookup = window.versionLookup = version_sources.Lookup(video, stale)
    opened = vars(video).get('versionOpenedFrom')
    window.versionOrigin = opened if opened is not None and version_sources.same_title(opened, video) else video
    window.versionRow = row
    window.versionChoices = version_sources.sources(video)
    window.versionPreferences = ()
    request = versions.requested(video)
    window.versionMissing = (retry and window.versionMissing) or bool(request and not versions.resolve(video, request))
    if window.versionMissing:
        show_button(window)
    if row is None:
        _active = ref
    across = ranking.enabled(video.server, video.TYPE)
    # Episode history also depends on the series and display order verified by discovery.
    window.versionReconciled = False
    # the saved file of the edition picked by hand can live in a library this item isn't in
    wanted = preferred_edition(video, across)
    window.versionPending = across and (
        video.TYPE == 'episode'
        or window.versionMissing
        # an offline file still names the edition whose saved copy may be playable in another library
        or any(
            version_state.saved(video, source.edition_id)
            for source in window.versionChoices or version_sources.sources(video, offline=True)
        )
        or (wanted is not None and bool(version_state.saved(video, wanted)))
    )

    def finish():
        results = lookup.run() if across else window.versionChoices
        with guard.lock:
            if lookup.stale() or window.versionToken is not token or window.video is not video:
                if window.versionToken is token and window.video is video and not guard.closed:
                    # only the selection moved on: coming back skips load(), so don't leave Play waiting for this
                    window.versionPending = False
                return
            if getattr(window, 'versionHeld', False) is True:
                # Play is preparing this target and its resume decision (PrePlayWindow.playVideo()): neither swap the
                # copy nor move its cursor now; a cancelled Play looks again
                window.versionDeferred = True
                window.versionPending = False
                return
            window.versionChoices = results
            if row is not None:
                from lib import version_tv

                window.versionPreferences = version_tv.preferences(video)
            before = video.viewOffset.asInt(), video.viewCount.asInt()
            progress.reconcile(results)
            eligible, edition = editions(results, video, across)
            if eligible and not window.playBtnClicked and not getattr(window, 'fromPlayback', False):
                # a one-time choice (Open from, a resume on another file) outranks the saved one for this visit
                once = vars(video).get('resumeVersion')
                record = version_state.saved(video, edition) if across and not once else {}
                choice = version_state.match(eligible, record) if record else None
                if record:
                    window.versionMissing = choice is None
                    if choice:
                        align(choice.item, choice.media)
                elif not request and not video.viewOffset.asInt() and len(eligible) > 1:
                    choice = ranking.apply_automatic(results, window.versionPreferences, item=video)
                if choice:
                    progress.activate(choice)
                    refresh(window, choice)
                elif before != (video.viewOffset.asInt(), video.viewCount.asInt()):
                    current_source = selected(results, video)
                    if current_source:
                        refresh(window, current_source)
            show_button(window)
            window.versionReconciled = True
            window.versionPending = False

    if across:
        setattr(finish, 'version_lookup', True)
        window.postpone_simple(finish)
    else:
        finish()


def valid(window):
    lookup = getattr(window, 'versionLookup', None)
    if not isinstance(lookup, version_sources.Lookup) or lookup.scope != versions.scope(lookup.item):
        return False
    row = window.versionRow
    return row is None or (window.episodeListControl.getSelectedItem() is row and row.dataSource is window.video)


def ready(window, restart=False):
    lookup = getattr(window, 'versionLookup', None)
    if isinstance(lookup, version_sources.Lookup) and lookup.scope != versions.scope(lookup.item):
        return False
    # The initial list only contains the opened item's files. A saved choice
    # may still be in another library. Never block the GUI on a network request.
    if valid(window) and getattr(window, 'versionPending', False) is True:
        util.showNotification(T(34021, 'Please wait ...'), header=T(35448, 'Versions'))
        return False
    if valid(window) and window.versionMissing:
        lookup, token = window.versionLookup, window.versionToken
        choose(window, restart)
        # a pick that couldn't be saved plays this time and leaves the retry (versionMissing) in place
        picked = window.versionToken is not token
        if not (window.versionLookup is lookup and valid(window) and (picked or not window.versionMissing)):
            return False
        # a generated queue would otherwise resolve (and ask about) the replacement again
        window.video.versionPrepared = versions.scope(window.video)
        return True
    if valid(window):
        source = selected(window.versionChoices, window.video)
        if source and not restart and 'versionConfirmed' not in vars(window.video):
            selected_source = confirm_choice(source, window.versionChoices, lambda: valid(window))
            if not selected_source:
                return False
            if selected_source is not source:
                refresh(window, selected_source)
        window.video.versionPrepared = versions.scope(window.video)
    return True


def choose(window, restart=False):
    if not valid(window):
        return False
    lookup, choices = window.versionLookup, window.versionChoices
    if not lookup.failed and not window.versionMissing and len(choices) < 2:
        return False
    best, reason = automatic(window, ranking.read(window.video.server))
    checked = selected(choices, window.video)
    expanded = False

    def rows():
        options = []
        if best:
            options.append(('auto', (T(35531, 'Automatic'), describe(best) + ' (' + reason + ')'), False))
        options.append(('details', T(35536, 'Hide file details') if expanded else T(35537, 'Show file details')))
        groups = {}
        for index, source in enumerate(choices):
            groups.setdefault(heading(source), []).append((index, source))
        for label, entries in groups.items():
            options.append(optionGroup(label))
            for index, source in entries:
                title = describe(source)
                options.append((index, (title, details(source)) if expanded else title, source is checked))
        if lookup.failed:
            options.append(('retry', T(35538, 'Retry version lookup')))
        if checked and window.versionRow is not None:
            options.append(('season', T(35539, 'Use this preference for the season')))
        if checked and versions.provider(window.video.server) == 'jellyfin':
            options.append(('label', T(35540, 'Edit edition name for current file')))
            if version_state.get(checked.item, 'label', checked.key).get('name'):
                options.append(('reset_label', T(35543, 'Clear edition name for current file')))
        return options

    def clicked(key):
        nonlocal expanded
        if key == 'details':
            expanded = not expanded
            return rows(), int(bool(best))

    title = (
        T(35541, 'Saved version unavailable. Choose another version') if window.versionMissing else T(35448, 'Versions')
    )
    picked = showOptionsDialog(title, rows(), non_playback=True, trim=False, on_choice=clicked)
    if (
        window.versionLookup is not lookup
        or not valid(window)
        or picked is None
    ):
        return True
    if picked == 'retry':
        load(window, window.versionRow, retry=True, same_visit=True)
        return True
    if picked == 'season' and checked:
        from lib import version_tv

        # the rest of the queue still belongs to the opened title's series
        saved = version_tv.prefer(checked, origin=window.versionOrigin)
        kept(saved, choice=False)
        window.versionPreferences = version_tv.preferences(window.video)
        return True
    if picked == 'label' and checked:
        from kodi_six import xbmcgui

        label = xbmcgui.Dialog().input(T(35542, 'Edition name'), defaultt=checked.edition)
        if label and valid(window):
            cleaned = label.replace('[', '').replace(']', '').strip()[:80]
            if cleaned:
                kept(version_state.move_edition(checked, cleaned, {'name': cleaned}), choice=False)
                load(window, window.versionRow, same_visit=True)
        return True
    if picked == 'reset_label' and checked:
        # back to the provider's name for the file
        provided = version_sources.provided_edition(checked.item, checked.media)
        kept(version_state.move_edition(checked, provided, {}), choice=False)
        load(window, window.versionRow, same_visit=True)
        return True
    if picked == 'auto' and versions.provider(window.video.server) == 'silo' and (
        window.video.server.pinnedFiles.get(str(window.video.ratingKey))
    ):
        # the room's pinned file plays whatever is chosen here: keep the saved version and the shown file as they are
        return True
    if picked == 'auto' and best:
        proposed = best
    elif isinstance(picked, int):
        proposed = choices[picked]
    else:
        return True
    if window.versionChoices is not choices:
        # discovery finished while the picker was open: keep the pick when its file is still offered
        choices = window.versionChoices
        proposed = next((source for source in choices if source.key == proposed.key), None)
        if proposed is None:
            util.showNotification(T(35514, 'No playable file'), header=T(35448, 'Versions'))
            return True
    early = getattr(window, 'versionReconciled', True) is False
    if getattr(window, 'versionPending', False) is True or early:
        # picked before the lookup finished, which reconciles (load()'s finish()): the files' history first
        with window._writeGuard.lock:
            progress.reconcile(choices)
    choice = confirm_choice(
        proposed,
        choices,
        lambda: valid(window) and window.versionLookup is lookup and window.versionChoices is choices,
        restart,
    )
    if not choice:
        return True
    # load()'s finish() commits under this lock too: a lookup finishing now can't land between the check and the pick
    with window._writeGuard.lock:
        if window.versionLookup is not lookup or not valid(window) or window.versionChoices is not choices:
            return True
        saved = True
        if choice is proposed:
            saved = save(
                choice,
                picked != 'auto',
                ranking.enabled(window.video.server, window.video.TYPE),
                origin=window.versionOrigin,
                cleared=[source.item for source in ranking.current_edition(choices, window.video)],
            )
            if picked == 'auto':
                ranking.apply_automatic([choice])
        window.versionToken = object()
        window.versionReconciled = True
        window.versionPending = False
        # a choice that wasn't saved plays this time: the saved one is still missing, and the retry stays
        if saved:
            window.versionMissing = False
        else:
            # this visit's one-time file: a restarted lookup doesn't bring the saved choice back over it
            versions.select_for_resume(choice.item, choice.media)
        refresh(window, choice)
        show_button(window)
    kept(saved)
    if early:
        # the pick cancelled the unfinished lookup: look again, so other libraries' copies still arrive
        load(window, window.versionRow, same_visit=True)
    return True
