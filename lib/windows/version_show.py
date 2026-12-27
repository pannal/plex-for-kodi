"""Build coverage from episode listings. No per-episode detail fetches."""

from plexnet import versions
from lib.i18n import T
from lib import util, version_ranking as ranking, version_sources, version_state, version_tv
from .dialog import optionGroup, showOptionsDialog


def load(window):
    show = window.mediaItem
    if show.TYPE != 'show' or window.fromWatchlist or getattr(window, 'tasks', None) is None:
        return
    window.setBoolProperty('show.versions', False)
    scope = versions.scope(show)
    token = window.showToken = object()
    guard = window._writeGuard

    def stale():
        return (
            guard.closed
            or window.mediaItem is not show
            or window.showToken is not token
            or versions.scope(show) != scope
        )

    def discover():
        failed = False
        entries = []
        try:
            shows = [show]
            if ranking.enabled(show.server, 'show'):
                section = str(show.get('librarySectionID') or '')
                # another show in the same library is no other source to choose from
                shows += [
                    copy
                    for copy in version_sources.copies(show, stale)
                    if not section or str(copy.get('librarySectionID') or '') != section
                ]
                if versions.provider(show.server) == 'jellyfin' and len(shows) > 1:
                    from jellynet.discovery_index import bind_series

                    # choices saved here must use the key its episodes read (version_tv.preference_key())
                    bind_series(show, shows[1:], stale, version_sources.compatible)
            # a choice needs another library's copy: without one, skip paging through every episode on each open
            for candidate in shows if len(shows) > 1 else ():
                if stale():
                    return
                episodes = list(candidate.all())
                entries.append((candidate, episodes))
        except Exception as error:
            util.DEBUG_LOG('Series lookup failed ({})', type(error).__name__)
            failed = True
        if stale():
            return
        version_tv.attach(show, entries, scope)
        multiple = failed or len(options(entries, '*')) > 1
        with guard.lock:
            if stale():
                return
            window.showVersions = scope, entries, failed
            window.setBoolProperty('show.versions', multiple)

    window.postpone_simple(discover)


def options(entries, number):
    result = []
    total = 0
    if entries:
        show, original = entries[0]
        if number == '*':
            total = sum(len(version_tv.season_items(show, n) or []) for n in {str(ep.parentIndex) for ep in original})
        else:
            total = len(version_tv.season_items(show, number) or [])
    for show, episodes in entries:
        subset = [ep for ep in episodes if number == '*' or str(ep.parentIndex) == number]
        if not subset:
            continue
        qualities = {ranking.resolution(m) for ep in subset for m in ep.media or ()}
        library = str(show.get('librarySectionTitle') or T(35547, 'Source {}').format(show.ratingKey))
        section = str(show.get('librarySectionID')) if versions.provider(show.server) != 'silo' else ''
        for quality in [q for q in ranking.RESOLUTIONS if q in qualities] or ['']:
            res_label = ranking.RESOLUTIONS.get(quality, '')
            title = ' \u00b7 '.join(part for part in (res_label, library) if part)
            label = (
                version_tv.coverage(subset, quality, max(total, len(subset)))
                if quality
                else T(35545, '{} episodes').format(len(subset))
            )
            result.append(
                (show, (title, label), {'library': section, 'resolution': quality, 'show': str(show.ratingKey)})
            )
    return result


def _qualifier(candidate):
    edition = str(candidate.get('editionTitle') or '')
    ordering = str(candidate.get('episodeOrdering') or '')
    return ' \u00b7 '.join(part for part in (edition, ordering) if part)


def choose(window, anchor=None):
    if not getattr(window, 'showVersions', None):
        return
    scope, entries, failed = window.showVersions
    show = window.mediaItem
    if scope != versions.scope(show):
        return
    row = window.subItemListControl.getSelectedItem()
    sections = [('*', T(35544, 'Whole series'))]
    if row and row.dataSource:
        sections.insert(0, (str(row.dataSource.index), row.dataSource.title))
    targets = []
    rows = []
    for sec_idx, (number, label) in enumerate(sections):
        identity = version_tv.preference_key(show, number)
        saved = version_state.get(show, 'tv', identity)
        auto_props = {'radio': '1'}
        if sec_idx > 0 and rows:
            auto_props['divider'] = '1'
        rows.append((('auto', number), (T(35531, 'Automatic'), label), not saved, auto_props))
        section_options = [
            (_qualifier(candidate), candidate, description, wanted)
            for candidate, description, wanted in options(entries, number)
        ]
        # Order unqualified sources before named edition/ordering groups so an unqualified source
        # never appears visually nested under a preceding edition heading.
        section_options.sort(key=lambda item: bool(item[0]))
        previous = ''
        first_in_section = True
        for qualifier, candidate, description, wanted in section_options:
            if qualifier and qualifier != previous:
                heading = f'{label} \u00b7 {qualifier}' if len(sections) > 1 else qualifier
                rows.append(optionGroup(heading))
                previous = qualifier
                first_in_section = False
            props = {'radio': '1'}
            if first_in_section:
                props['divider'] = '1'
                first_in_section = False
            rows.append((len(targets), description, saved == wanted, props))
            targets.append((candidate, number, wanted))
    if failed:
        retry_props = {'divider': '1'} if rows else {}
        rows.append(('retry', T(35538, 'Retry version lookup'), False, retry_props))
    if anchor is None and hasattr(window, 'actionRowAnchor'):
        from . import version_menu

        anchor = window.actionRowAnchor(version_menu.BUTTON)
    selected_idx = next((i for i, r in enumerate(rows) if len(r) > 2 and r[2]), 0)
    picked = showOptionsDialog(
        T(35448, 'Versions'),
        rows,
        non_playback=True,
        selected_idx=selected_idx,
        trim=False,
        anchor=anchor,
    )
    if picked is None or scope != versions.scope(window.mediaItem):
        return
    if picked == 'retry':
        load(window)
        return
    if isinstance(picked, tuple):
        candidate, number, wanted = show, picked[1], {}
    else:
        candidate, number, wanted = targets[picked]
    from . import version_menu

    if not version_menu.kept(version_state.put(candidate, 'tv', version_tv.preference_key(candidate, number), wanted),
                             choice=False):
        return
    if candidate is not show and not version_sources.same_series(show, candidate):
        window.openItem(item=candidate)
    elif version_tv.series(show) != version_tv.series(candidate):
        version_menu.kept(version_state.put(show, 'tv', version_tv.preference_key(show, number), wanted), choice=False)
