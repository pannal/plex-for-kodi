"""Discover only the open title. Discard results when the user leaves it."""

from plexnet import versions, plexapp
from lib.i18n import T
from lib import util, version_sources, version_state, version_progress as progress, version_ranking as ranking
from . import kodigui
from .dialog import showOptionsDialog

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
    return ' \u00b7 '.join(str(value) for value in labels if value)


def source_resolution(source):
    media = getattr(source, 'media', None)
    if media is None:
        return ''
    return ranking.RESOLUTIONS.get(ranking.resolution(media), '')


def source_duration(source):
    media = getattr(source, 'media', None)
    if media is None:
        return 0
    return media.duration.asInt() or vars(source.item).get('versionDuration') or source.item.duration.asInt()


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
    ) or T(35532, 'File {}').format(source.media.id)


def filename(path):
    return str(path or '').partition('?')[0].replace('\\', '/').rsplit('/', 1)[-1]


def file_name(source):
    media = getattr(source, 'media', None)
    if media is None:
        return ''
    parts = getattr(media, 'parts', None) or ()
    part_file = parts[0].file if parts else ''
    return filename(part_file) or filename(media.get('sourceName'))


def file_title(source):
    media = getattr(source, 'media', None)
    if media is None:
        return describe(source)
    return join(source_resolution(source), getattr(source, 'library', '')) or describe(source)


_VIDEO_CODECS = {
    'hevc': 'HEVC',
    'h265': 'HEVC',
    'h264': 'H.264',
    'avc': 'H.264',
    'av1': 'AV1',
    'vc1': 'VC-1',
    'vp9': 'VP9',
    'mpeg4': 'MPEG4',
    'mpeg2video': 'MPEG2',
}


def _format_video_codec(codec):
    raw = str(codec or '').strip()
    if not raw:
        return ''
    return _VIDEO_CODECS.get(raw.lower(), raw.upper())


def _dv_el_label(source):
    media = getattr(source, 'media', None)
    parts = getattr(media, 'parts', None) or ()
    video = parts[0].getSelectedStreamOfType(1) if parts else None
    if not video or not (str(video.DOVIProfile or '') or video.DOVIPresent.asBool()):
        return ''
    el = video.get('DOVIELPresent')
    if el is None or str(el) == '':
        return ''
    return 'EL' if video.DOVIELPresent.asBool() else 'No EL'


def file_subtitle(source, inferred=False):
    media = getattr(source, 'media', None)
    if media is None or not getattr(media, 'parts', None):
        return ''
    audio = media.parts[0].getSelectedStreamOfType(2)
    codec = ranking.audio_format(audio, inferred=inferred)
    audio_label = ' '.join(
        str(part)
        for part in (ranking.AUDIO.get(codec, codec), audio and audio.getChannels())
        if part
    )
    hdr = ' + '.join(ranking.HDR[v] for v in ranking.values(source, 'hdr'))
    lang = audio and (audio.language or audio.languageCode)
    return join(hdr, audio_label, lang)


def _folder_segments(source):
    media = getattr(source, 'media', None)
    if media is None:
        return ()
    parts = getattr(media, 'parts', None) or ()
    raw = str(parts[0].file if parts else '').partition('?')[0].replace('\\', '/')
    if '/' not in raw:
        return ()
    return tuple(seg for seg in raw.rsplit('/', 1)[0].split('/') if seg)


def _differing_extras(group, expanded_inline=False):
    """For a group of colliding (title, subtitle) sources, compute concise distinguishing suffixes per source."""
    n = len(group)
    extras = [[] for _ in range(n)]

    def _collect_vals(vals):
        if len(set(vals)) > 1:
            for i, val in enumerate(vals):
                if val:
                    extras[i].append(val)

    def _collect(extractor):
        _collect_vals([extractor(src) for src in group])

    def _bitrate_label(src):
        media = getattr(src, 'media', None)
        rate = media.bitrate.asInt() if media is not None else 0
        return f'{rate / 1000:g} Mbps' if rate else ''

    def _size_label(src):
        media = getattr(src, 'media', None)
        size = sum(p.size.asInt() for p in (getattr(media, 'parts', None) or ())) if media is not None else 0
        return _format_size(size) if size else ''

    def _codec_label(src):
        media = getattr(src, 'media', None)
        return _format_video_codec(media.videoCodec) if media is not None else ''

    def _duration_label(src):
        dur = source_duration(src)
        return util.remainingTimeToShortText(dur) if dur else ''

    def _container_label(src):
        media = getattr(src, 'media', None)
        cont = str(media.get('container') or '').strip() if media is not None else ''
        return cont.upper() if cont else ''

    def _source_name_label(src):
        media = getattr(src, 'media', None)
        raw = str(media.get('sourceName') or '').strip() if media is not None else ''
        if not raw:
            return ''
        return filename(raw) if ('/' in raw or '\\' in raw) else raw

    if expanded_inline:
        _collect(_dv_el_label)
    else:
        for extractor in (_dv_el_label, _codec_label, _bitrate_label, _size_label, _duration_label):
            _collect(extractor)

    if len({tuple(items) for items in extras}) < n:
        _collect(_container_label)

    if not expanded_inline and len({tuple(items) for items in extras}) < n:
        _collect(file_name)

    if len({tuple(items) for items in extras}) < n:
        _collect(_source_name_label)

    if len({tuple(items) for items in extras}) < n:
        segs = [_folder_segments(src) for src in group]
        max_depth = max((len(s) for s in segs), default=0)
        for offset in range(1, max_depth + 1):
            _collect_vals([s[-offset] if len(s) >= offset else '' for s in segs])
            if len({tuple(items) for items in extras}) >= n:
                break

    return [join(*items) for items in extras]


def _format_size(size):
    if size >= 1000000000:
        return f'{size / 1000000000:.1f} GB'
    return f'{size / 1000000:.1f} MB'


def file_tech(source):
    media = getattr(source, 'media', None)
    if media is None:
        return ''
    rate = media.bitrate.asInt()
    size = sum(p.size.asInt() for p in (media.parts or ()))
    duration = source_duration(source)
    return join(
        rate and f'{rate / 1000:g} Mbps',
        size and _format_size(size),
        media.videoCodec,
        duration and util.remainingTimeToShortText(duration),
    )


def details(source):
    return join(file_tech(source), file_name(source))


def file_detail_props(source, expanded):
    if not expanded:
        return {}
    props = {'detail.title': file_title(source)}
    tech = file_tech(source)
    name = file_name(source)
    if tech:
        props['detail.tech'] = tech
    if name:
        props['detail.file'] = name
    return props


def auto_subtitle(best, reason):
    res = source_resolution(best)
    chosen = T(35610, 'Chosen by {}').format(reason) if reason else ''
    return join(res, chosen)


def edition_subtitle(entries):
    sources = [source for _, source in entries]
    duration = next((source_duration(s) for s in sources if source_duration(s)), 0)
    found_res = {ranking.resolution(s.media) for s in sources if getattr(s, 'media', None) is not None}
    resolutions = '/'.join(ranking.RESOLUTIONS[r] for r in ranking.RESOLUTIONS if r in found_res)
    offset = 0
    count = 0
    for source in sources:
        data = progress.timeline(source)
        s_offset = data['offset'] if data else source.item.viewOffset.asInt()
        s_count = data['count'] if data else source.item.viewCount.asInt()
        offset = max(offset, s_offset)
        count = max(count, s_count)
    status = (
        T(35534, 'Resume at {}').format(util.remainingTimeToShortText(offset))
        if offset
        else T(35535, 'Watched')
        if count
        else ''
    )
    return join(
        duration and util.remainingTimeToShortText(duration),
        resolutions,
        status,
    )


def heading(source):
    # the opened item's own runtime: refresh() overwrites item.duration with the shown file's
    duration = source_duration(source)
    data = progress.timeline(source)
    offset = data['offset'] if data else source.item.viewOffset.asInt()
    count = data['count'] if data else source.item.viewCount.asInt()
    return join(
        source.edition,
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


def confirm_choice(proposed, choices, valid, restart=False, anchor=None):
    """A one-time resume must never change either saved selection."""
    if restart:
        # starting over was already chosen: no timeline to reconcile or confirm
        for choice in choices:
            vars(choice.item).pop('versionConfirmed', None)
        return proposed if valid() else None

    def ask(*args, **kwargs):
        if anchor is not None and 'anchor' not in kwargs:
            kwargs['anchor'] = anchor
        answer = showOptionsDialog(*args, **kwargs)
        # a stale pick's answer must not change the shared item's resume state
        return answer if valid() else None

    choice = progress.confirm(proposed, choices, ask)
    if not choice or not valid():
        return None
    if choice is not proposed:
        versions.select_for_resume(choice.item, choice.media)
    return choice


def direct(item, restart=False, anchor=None):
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
            anchor=anchor,
        )
        if index is None or lookup.stale():
            return None
        choice = confirm_choice(eligible[index], choices, lambda: not lookup.stale(), restart, anchor=anchor)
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
            anchor = window.actionRowAnchor(BUTTON) if hasattr(window, 'actionRowAnchor') else None
            selected_source = confirm_choice(source, window.versionChoices, lambda: valid(window), anchor=anchor)
            if not selected_source:
                return False
            if selected_source is not source:
                refresh(window, selected_source)
        window.video.versionPrepared = versions.scope(window.video)
    return True


def _edition_groups(choices):
    """Group indexed choices by edition_id preserving order: [(edition_id, label, [(index, source), ...])]."""
    groups = []
    by_id = {}
    for index, source in enumerate(choices):
        eid = getattr(source, 'edition_id', source.edition)
        label = source.edition or ''
        if eid not in by_id:
            entry = (eid, label, [])
            by_id[eid] = entry
            groups.append(entry)
        by_id[eid][2].append((index, source))
    return groups


def _append_section(options, section):
    """Append rows to options, placing a hairline divider above section[0] when options is non-empty."""
    if not section:
        return
    if options:
        key, label, active, props = section[0]
        section[0] = (key, label, active, dict(props, divider='1'))
    options.extend(section)


def choose(window, restart=False, anchor=None):
    if not valid(window):
        return False
    lookup, choices = window.versionLookup, window.versionChoices
    if not lookup.failed and not window.versionMissing and len(choices) < 2:
        return False
    prefs = ranking.read(window.video.server)
    best, reason = automatic(window, prefs)
    checked = selected(choices, window.video)
    expanded = bool(util.getSetting('versions_file_details', False))
    has_side_card = kodigui.themeShipsTemplates()
    inferred_audio = bool(prefs.get('inferred', False))

    groups = _edition_groups(choices)
    unlabeled_entries = [item for _, label, entries in groups if not label for item in entries]
    named_groups = [(eid, label, entries) for eid, label, entries in groups if label]
    named_by_id = {eid: (label, entries) for eid, label, entries in named_groups}

    # Case 1: single edition (or all unlabeled) -> straight to VERSIONS quality list
    # Case 2: mixed (unlabeled + >=1 named edition) -> unlabeled radio rows + divider + named edition '>' rows
    # Case 3: 2+ named editions (no unlabeled) -> Level 1 EDITIONS list, Right/OK drills into Level 2
    is_mixed = bool(unlabeled_entries) and len(named_groups) >= 1
    is_editions_root = not unlabeled_entries and len(named_groups) >= 2

    current_edition = None  # None = top level, else edition_id drilled into Level 2
    auto_target = best

    def rank_for(entries):
        ed_sources = [s for _, s in entries]
        if best in ed_sources:
            return best, reason
        if not ed_sources:
            return None, ''
        origin = getattr(window, 'versionOrigin', None)
        origin_lib = str(origin.get('librarySectionID')) if origin is not None and hasattr(origin, 'get') else ''
        eligible = ranking.honored(ed_sources, window.video)
        return ranking.rank(eligible, prefs, origin_lib, getattr(window, 'versionPreferences', ()))

    def file_rows(entries):
        inline_details = bool(expanded and not has_side_card)
        base = []
        for index, source in entries:
            title = file_title(source)
            sub = details(source) if inline_details else file_subtitle(source, inferred=inferred_audio)
            base.append([index, source, title, sub])
        buckets = {}
        for pos, (_, _, title, sub) in enumerate(base):
            buckets.setdefault((title, sub), []).append(pos)
        for positions in buckets.values():
            if len(positions) < 2:
                continue
            suffixes = _differing_extras([base[pos][1] for pos in positions], expanded_inline=inline_details)
            for pos, suffix in zip(positions, suffixes):
                if suffix:
                    base[pos][3] = join(base[pos][3], suffix)
        rows = []
        for index, source, title, sub in base:
            props = {'radio': '1'}
            props.update(file_detail_props(source, expanded))
            rows.append((index, (title, sub) if sub else title, source is checked, props))
        return rows

    def edition_row(eid, label, entries):
        sub = edition_subtitle(entries)
        active = any(s is checked for _, s in entries)
        return (('edition', eid), (label, sub) if sub else label, active, {'more': '1'})

    def context_rows():
        actions = []
        if lookup.failed:
            actions.append(('retry', T(35538, 'Retry version lookup'), False, {}))
        if checked and window.versionRow is not None:
            actions.append(('season', T(35539, 'Use this preference for the season'), False, {}))
        if checked and versions.provider(window.video.server) == 'jellyfin':
            actions.append(('label', T(35540, 'Edit edition name for current file'), False, {}))
            if version_state.get(checked.item, 'label', checked.key).get('name'):
                actions.append(('reset_label', T(35543, 'Clear edition name for current file'), False, {}))
        return actions

    def details_toggle_row():
        return ('details', T(35611, 'File details'), False, {'toggle': '1', 'checked': '1' if expanded else ''})

    def focus_index(options, preferred_key=None):
        if preferred_key is not None:
            for i, row in enumerate(options):
                if row[0] == preferred_key:
                    return i
        for i, row in enumerate(options):
            if row[2]:
                return i
        for i, row in enumerate(options):
            if isinstance(row[0], int):
                return i
        return 0

    def quality_rows(entries):
        nonlocal auto_target
        ed_best, ed_reason = rank_for(entries)
        auto_target = ed_best
        options = []
        if ed_best:
            sub = auto_subtitle(ed_best, ed_reason)
            options.append(('auto', (T(35531, 'Automatic'), sub) if sub else T(35531, 'Automatic'), False, {'radio': '1'}))
        _append_section(options, file_rows(entries))
        return options

    def build_view(focus_key=None):
        nonlocal auto_target
        missing_title = T(35541, 'Saved version unavailable. Choose another version')
        if current_edition is not None and current_edition in named_by_id:
            ed_label, entries = named_by_id[current_edition]
            options = quality_rows(entries)
            if entries:
                _append_section(options, [details_toggle_row()])
            _append_section(options, context_rows())
            return options, focus_index(options, focus_key), ed_label

        if is_editions_root:
            auto_target = best
            options = [edition_row(eid, label, entries) for eid, label, entries in named_groups]
            _append_section(options, context_rows())
            heading_text = missing_title if window.versionMissing else T(34035, 'Editions')
            return options, focus_index(options, focus_key), heading_text

        if is_mixed:
            options = quality_rows(unlabeled_entries)
            _append_section(options, [edition_row(eid, label, entries) for eid, label, entries in named_groups])
            _append_section(options, [details_toggle_row()])
            _append_section(options, context_rows())
            heading_text = missing_title if window.versionMissing else T(35448, 'Versions')
            return options, focus_index(options, focus_key), heading_text

        # Case 1: single edition (named or unlabeled) or empty/fallback list
        entries = list(enumerate(choices))
        options = quality_rows(entries)
        if entries:
            _append_section(options, [details_toggle_row()])
        _append_section(options, context_rows())
        heading_text = missing_title if window.versionMissing else T(35448, 'Versions')
        return options, focus_index(options, focus_key), heading_text

    def clicked(key):
        nonlocal expanded, current_edition
        if key == 'details':
            expanded = not expanded
            util.setSetting('versions_file_details', expanded)
            options, _, _ = build_view()
            toggle_idx = next((i for i, row in enumerate(options) if row[0] == 'details'), 0)
            return options, toggle_idx
        if isinstance(key, tuple) and len(key) == 2 and key[0] == 'edition' and key[1] in named_by_id:
            current_edition = key[1]
            return build_view()
        return None

    def go_back():
        nonlocal current_edition
        if current_edition is not None:
            previous = ('edition', current_edition)
            current_edition = None
            return build_view(focus_key=previous)
        return None

    if anchor is None and hasattr(window, 'actionRowAnchor'):
        anchor = window.actionRowAnchor(BUTTON)
    init_rows, init_idx, init_heading = build_view()
    picked = showOptionsDialog(
        init_heading,
        init_rows,
        non_playback=True,
        selected_idx=init_idx,
        trim=False,
        on_choice=clicked,
        on_back=go_back,
        anchor=anchor,
    )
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
    if picked == 'auto' and auto_target:
        proposed = auto_target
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
        anchor=anchor,
    )
    if not choice:
        return True
    # load()'s finish() commits under this lock too: a lookup finishing now can't land between the check and the pick
    with window._writeGuard.lock:
        if window.versionLookup is not lookup or not valid(window) or window.versionChoices is not choices:
            return True
        saved = True
        if choice is proposed:
            choice_eid = getattr(choice, 'edition_id', choice.edition)
            cleared = [
                source.item
                for source in choices
                if getattr(source, 'edition_id', source.edition) == choice_eid
            ]
            saved = save(
                choice,
                picked != 'auto',
                ranking.enabled(window.video.server, window.video.TYPE),
                origin=window.versionOrigin,
                cleared=cleared,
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
