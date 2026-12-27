"""Preferences apply to generated TV queues only. Keep curated lists intact."""

from collections import defaultdict
from plexnet import versions
from lib.i18n import T
from lib import util, version_progress as progress, version_ranking as ranking, version_state as state
from lib import version_sources as sources


def series(item):
    if vars(item).get('versionSeries'):
        return item.versionSeries
    if item.TYPE == 'show':
        return sources.agent_id(item) or str(item.ratingKey)
    return str(item.get('grandparentGuid') or item.get('grandparentRatingKey'))


def preference_key(item, number):
    if item.TYPE == 'show':
        edition, order = item.get('editionTitle'), item.get('episodeOrdering')
    else:
        edition, order = item.get('versionShowEdition'), item.get('versionShowOrder')
    return series(item), str(edition), str(order), number


def preferences(item):
    if not series(item) or not ranking.enabled(item.server, 'show'):
        return []
    season = str(item.get('parentIndex'))
    return [
        record
        for number in (season, '*')
        if number
        for record in [state.get(item, 'tv', preference_key(item, number))]
        if record
    ]


def prefer(source, origin=None):
    """origin: the episode a queue was opened from, when it's another copy's series: it gets the preference in the
    same write, so both series have it or neither does."""
    item = source.item
    inferred = ranking.read(item.server).get('inferred', False)
    wanted = {k: v[0] for k in ranking.CRITERIA for v in [ranking.values(source, k, inferred=inferred)] if v}
    records = [(item, 'tv', preference_key(item, str(item.parentIndex)), wanted)]
    if origin is not None and series(origin) != series(item):
        records.append((origin, 'tv', preference_key(origin, str(origin.parentIndex)), wanted))
    return state.put_all(item, records)


def coverage(episodes, quality, total=None):
    count = sum(any(ranking.resolution(m) == quality for m in ep.media or ()) for ep in episodes)
    return T(35546, '{} available for {} of {} episodes').format(
        ranking.RESOLUTIONS.get(quality, quality), count, total or len(episodes)
    )


def span(episode):
    try:
        first = int(episode.index)
        last = int(episode.get('indexEnd') or first)
        if 0 < first <= last and last - first < 100:
            return range(first, last + 1)
    except (ValueError, TypeError):
        pass
    return range(0)


def fill_gaps(original, other):
    """Require an exact ID anchor and reject reordered, conflicting or overlapping slots."""
    if not original or not other:
        return original
    slots = {number: ep for ep in original for number in span(ep)}
    original_slots = set(slots)
    editions = {str(ep.get('editionTitle')) for ep in original}
    verified = False
    extra = []
    for candidate in other:
        numbers = span(candidate)
        if not numbers or not (sources.agent_id(candidate) or sources.external_ids(candidate)):
            continue
        if editions != {str(candidate.get('editionTitle'))}:
            return original
        overlap = [slots[n] for n in numbers if n in slots]
        if overlap:
            if any(span(ep) != numbers or not sources.same_episode(ep, candidate) for ep in overlap):
                return original
            if numbers.start in original_slots:
                verified = True
        elif any(sources.same_title(ep, candidate) for ep in [*original, *extra]):
            return original
        else:
            extra.append(candidate)
            slots.update({n: candidate for n in numbers})
    if not verified or not extra:
        return original
    # Insert only the missing episodes. The original order, including specials, is authoritative.
    result = list(original)
    for episode in sorted(extra, key=lambda e: int(e.index)):
        index = next((i for i, ep in enumerate(result) if ep.index.asInt() > episode.index.asInt()), len(result))
        result.insert(index, episode)
    return result


def attach(show, entries, scope=None):
    """One profile-bound snapshot of the lightweight listings for a show."""
    vars(show).pop('versionSeasons', None)
    if not entries or entries[0][0] is not show:
        return
    merged = {}
    for candidate, episodes in entries:
        if candidate is not show and not sources.same_series(show, candidate):
            continue
        seasons = defaultdict(list)
        for ep in episodes:
            if ep.get('grandparentRatingKey') != candidate.ratingKey:
                continue
            sources.bind_series(ep, show)
            seasons[str(ep.parentIndex)].append(ep)
        if candidate is show:
            merged.update(seasons)
        else:
            for number, rows in seasons.items():
                if number in merged and number not in ('0', ''):
                    merged[number] = fill_gaps(merged[number], rows)
    if len(entries) > 1:
        show.versionSeasons = (versions.scope(show) if scope is None else scope, merged)


def forget(show, episode):
    """A deleted episode leaves the merged seasons too: EpisodesPaginator.getData() pages them."""
    snapshot = getattr(show, '__dict__', {}).get('versionSeasons')
    if not snapshot:
        return
    for rows in snapshot[1].values():
        # in place: a paginator pages this list (EpisodesPaginator.versionRows)
        rows[:] = [row for row in rows if not (row.server is episode.server and row.ratingKey == episode.ratingKey)]


def season_items(show, number):
    snapshot = getattr(show, '__dict__', {}).get('versionSeasons')
    if snapshot and snapshot[0] == versions.scope(show) and ranking.enabled(show.server, 'show'):
        return snapshot[1].get(str(number))
    return None


def queue(show, items, unwatched=False):
    for ep in items:
        # the show's edition and episode order key its saved preferences (preference_key()), one library or several
        if ep.get('grandparentRatingKey') == show.ratingKey and not vars(ep).get('versionSeries'):
            sources.bind_series(ep, show)
    snapshot = getattr(show, '__dict__', {}).get('versionSeasons')
    if not snapshot:
        return items
    result = list(items)
    # Whole-show Play receives an already filtered list, which can omit a
    # season whose only unwatched episode belongs to another library.
    numbers = snapshot[1] if unwatched else {str(ep.parentIndex) for ep in result}
    for number in numbers:
        rows = season_items(show, number) or []
        for row in rows:
            if row.grandparentRatingKey == show.ratingKey:
                continue
            if unwatched:
                # the listing's state is from when the show opened: playback here since records it locally
                progress.cards([row])
                # unwatched as all(unwatched=True) means it: never played, in progress or not
                if row.isPlayed:
                    continue
            # the slot may have been filled since discovery: the fresh row stays
            slots = set(span(row))
            season = row.parentIndex.asInt()
            if any(
                ep.ratingKey == row.ratingKey or (ep.parentIndex.asInt() == season and slots & set(span(ep)))
                for ep in result
            ):
                continue
            at = next(
                (
                    i
                    for i, ep in enumerate(result)
                    if (ep.parentIndex.asInt(), ep.index.asInt()) > (row.parentIndex.asInt(), row.index.asInt())
                ),
                len(result),
            )
            result.insert(at, row)
    return result


def replace(items, selected, original=None):
    # An unmatched element would make BasePlaylist.setCurrent replace the last item.
    result = list(items)
    # The picker verified the original row before replacing it with a different library's copy.
    # Fresh allLeaves rows can lack that verification metadata. Retain the original slot by ID.
    if original is not None and original.server is selected.server:
        for pos, item in enumerate(result):
            if item.server is original.server and item.ratingKey == original.ratingKey:
                result[pos] = selected
                return result
    for pos, item in enumerate(result):
        if item.ratingKey == selected.ratingKey or sources.same_episode(item, selected):
            result[pos] = selected
            return result
    return [selected]


def resolve(item):
    from lib.windows import version_menu

    selected = version_menu.direct(item)
    prefs = preferences(item)
    if (
        selected
        and prefs
        and prefs[0].get('library')
        and 'library' not in ranking.read(item.server).get('disabled', [])
    ):
        library = selected.get('librarySectionID')
        # the viewer's own pick (saved, or for this playback) isn't a fallback
        explicit = versions.requested(item) or any(
            state.saved(item, s.edition_id) for s in sources.sources(item, offline=True)
        )
        if library and prefs[0]['library'] != library and not explicit:
            util.showNotification(
                T(35568, 'Preferred library unavailable. Playing {}').format(
                    selected.get('librarySectionTitle') or T(35569, 'another copy')
                )
            )
    return selected


def prepare(queue):
    item = queue.current()
    if item.TYPE != 'episode' or getattr(queue, 'versionQueue', False) is not True:
        return item
    if vars(item).pop('versionPrepared', None) == versions.scope(item):
        return item
    item.softReload(checkFiles=1, includeChapters=1, includeMarkers=1)
    from plexnet.serverdecision import DecisionFailure

    if getattr(item, 'reloadFailed', False):
        # deleted, or the server didn't answer: stop here rather than play what the queue had before
        util.showNotification(T(32313, 'This item is currently unavailable.'), header=T(32448, 'Playback Failed!'))
        raise DecisionFailure('unavailable', T(32313, 'This item is currently unavailable.'))
    selected = resolve(item)
    if selected is None:
        raise DecisionFailure('cancelled', T(35552, 'Playback cancelled'))
    selected.versionPrepared = None
    if selected is not item:
        index = queue._shuffle[queue.pos] if queue._shuffle else queue.pos
        queue._items[index] = selected
    return selected
