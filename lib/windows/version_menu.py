"""Discover only the open title. Discard results when the user leaves it."""

from plexnet import versions, plexapp
from lib.i18n import T
from lib import util, version_sources, version_state, version_progress as progress, version_ranking as ranking
from .dialog import showOptionsDialog, optionGroup

_active = None
BUTTON = 326


def current():
    window = _active() if _active else None
    if window and not window._writeGuard.closed and window.versionLookup.scope == versions.scope(window.versionOrigin):
        return window
    return None


def automatic(window, prefs):
    eligible = ranking.current_edition(window.versionChoices, window.video)
    return ranking.rank(eligible, prefs, str(window.versionOrigin.get('librarySectionID')), window.versionPreferences)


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
    duration = source.media.duration.asInt() or source.item.duration.asInt()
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


def selected(choices, item):
    return progress.active(choices, item)


def confirm_choice(proposed, choices, valid):
    """A one-time resume must never change either saved selection."""
    choice = progress.confirm(proposed, choices, showOptionsDialog)
    if not choice or not valid():
        return None
    if choice is not proposed:
        versions.select_for_resume(choice.item, choice.media)
    return choice


def direct(item):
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
    eligible = ranking.current_edition(choices, item)
    if not eligible:
        return item
    progress.reconcile(choices)
    saved = version_state.saved(item, eligible[0].edition_id) if across else {}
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
        choice = confirm_choice(eligible[index], choices, lambda: not lookup.stale())
        if not choice:
            return None
        if choice is eligible[index]:
            versions.remember(choice.item, choice.media)
            if across:
                version_state.remember(choice, True)
        return prepared(choice)
    if not choice:
        preferences = ()
        if item.TYPE == 'episode':
            from lib import version_tv

            preferences = version_tv.preferences(item)
        choice, _ = ranking.rank(eligible, ranking.read(item.server), eligible[0].library_id, preferences)
    proposed = choice
    choice = confirm_choice(proposed, choices, lambda: not lookup.stale())
    if not choice:
        return None
    target = choice.item
    if choice is proposed:
        versions.select(target, choice.media)
        target.versionScope = versions.scope(target)
        target.automaticVersion = versions.identity(choice.media)
    return prepared(choice)


def prepared(choice):
    """Ready to play: version_tv.prepare() doesn't resolve (and ask) again."""
    target = choice.item
    if choice.media.duration.asInt():
        target.set('duration', choice.media.duration)
    target.versionPrepared = versions.scope(target)
    return target


def refresh(window, source):
    item = window.video = source.item
    if source.media.duration.asInt():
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


def load(window, row=None, retry=False):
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

    versions.begin_selection(video)
    lookup = window.versionLookup = version_sources.Lookup(video, stale)
    window.versionOrigin = video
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
    window.versionPending = across and (
        video.TYPE == 'episode'
        or window.versionMissing
        or any(version_state.saved(video, source.edition_id) for source in window.versionChoices)
    )

    def finish():
        results = lookup.run() if across else window.versionChoices
        with guard.lock:
            if lookup.stale() or window.versionToken is not token or window.video is not video:
                return
            window.versionChoices = results
            if row is not None:
                from lib import version_tv

                window.versionPreferences = version_tv.preferences(video)
            before = video.viewOffset.asInt(), video.viewCount.asInt()
            progress.reconcile(results)
            eligible = ranking.current_edition(results, video)
            if eligible and not window.playBtnClicked and not getattr(window, 'fromPlayback', False):
                record = version_state.saved(video, eligible[0].edition_id) if across else {}
                choice = version_state.match(eligible, record) if record else None
                if record:
                    window.versionMissing = choice is None
                    if choice:
                        versions.select(choice.item, choice.media)
                elif not request and not video.viewOffset.asInt() and len(eligible) > 1:
                    choice = ranking.apply_automatic(results, window.versionPreferences)
                if choice:
                    progress.activate(choice)
                    refresh(window, choice)
                elif before != (video.viewOffset.asInt(), video.viewCount.asInt()):
                    current_source = selected(results, video)
                    if current_source:
                        refresh(window, current_source)
            show_button(window)
            window.versionPending = False

    if across:
        setattr(finish, 'version_lookup', True)
        window.postpone_simple(finish)
    else:
        finish()


def valid(window):
    lookup = getattr(window, 'versionLookup', None)
    if not isinstance(lookup, version_sources.Lookup) or lookup.scope != versions.scope(window.versionOrigin):
        return False
    row = window.versionRow
    return row is None or (window.episodeListControl.getSelectedItem() is row and row.dataSource is window.video)


def ready(window, restart=False):
    lookup = getattr(window, 'versionLookup', None)
    if isinstance(lookup, version_sources.Lookup) and lookup.scope != versions.scope(window.versionOrigin):
        return False
    # The initial list only contains the opened item's files. A saved choice
    # may still be in another library. Never block the GUI on a network request.
    if valid(window) and getattr(window, 'versionPending', False) is True:
        util.showNotification(T(34021, 'Please wait ...'), header=T(35448, 'Versions'))
        return False
    if valid(window) and window.versionMissing:
        lookup = window.versionLookup
        choose(window)
        return window.versionLookup is lookup and valid(window) and not window.versionMissing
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


def choose(window):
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
        or window.versionChoices is not choices
    ):
        return True
    if picked == 'retry':
        load(window, window.versionRow, retry=True)
        return True
    if picked == 'season' and checked:
        from lib import version_tv

        version_tv.prefer(checked)
        window.versionPreferences = version_tv.preferences(window.video)
        return True
    if picked == 'label' and checked:
        from kodi_six import xbmcgui

        label = xbmcgui.Dialog().input(T(35542, 'Edition name'), defaultt=checked.edition)
        if label and valid(window):
            cleaned = label.replace('[', '').replace(']', '').strip()[:80]
            if cleaned:
                version_state.put(checked.item, 'label', checked.key, {'name': cleaned})
                load(window, window.versionRow)
        return True
    if picked == 'reset_label' and checked:
        version_state.put(checked.item, 'label', checked.key, {})
        load(window, window.versionRow)
        return True
    if picked == 'auto' and best:
        proposed = best
    elif isinstance(picked, int):
        proposed = choices[picked]
    else:
        return True
    if getattr(window, 'versionPending', False) is True:
        # picked before the lookup finished, which reconciles (load()'s finish()): the files' history first
        with window._writeGuard.lock:
            progress.reconcile(choices)
    choice = confirm_choice(
        proposed,
        choices,
        lambda: valid(window) and window.versionLookup is lookup and window.versionChoices is choices,
    )
    if not choice:
        return True
    # load()'s finish() commits under this lock too: a lookup finishing now can't land between the check and the pick
    with window._writeGuard.lock:
        if window.versionLookup is not lookup or not valid(window) or window.versionChoices is not choices:
            return True
        if choice is proposed:
            if picked == 'auto':
                for source in ranking.current_edition(choices, window.video):
                    versions.clear(source.item)
                ranking.apply_automatic([choice])
            else:
                versions.remember(choice.item, choice.media)
            if ranking.enabled(window.video.server, window.video.TYPE):
                version_state.remember(choice, picked != 'auto')
        window.versionToken = object()
        window.versionPending = False
        window.versionMissing = False
        refresh(window, choice)
        show_button(window)
    return True
