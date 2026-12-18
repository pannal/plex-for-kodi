"""
Watched state on Silo, from Plex's paths: /:/scrobble and /:/unscrobble (Mark as played and unplayed: plexnet
Video.markWatched(), markUnwatched()) are POST and DELETE /api/v2/watched/{id} - a season or a show marks every
episode - and Remove from Continue Watching dismisses the card via PUT /api/v2/home/dismissals/{surface}/{id},
falling back to clearing the resume position (DELETE /api/v2/progress/{id}/position) when dismissal metadata is
absent or an older server lacks the dismissals endpoint.
"""

from urllib.parse import quote

from .errors import SiloError
from .home import isNextUpRow
from .items import container

# Plex's path -> (method, Silo path) for the item named by the path's key or ratingKey
ROUTES = {
    '/:/scrobble': ('POST', '/api/v2/watched/{0}'),
    '/:/unscrobble': ('DELETE', '/api/v2/watched/{0}'),
    '/actions/removeFromContinueWatching': ('DELETE', '/api/v2/progress/{0}/position'),
}

# HTTP statuses returned by an older Silo server that does not implement /api/v2/home/dismissals
DISMISSAL_UNSUPPORTED = frozenset((404, 405, 501))


def _quoteId(contentId):
    return quote(str(contentId), safe=':')


def _dismissalFor(item):
    """The (surface, body) for PUT /api/v2/home/dismissals/{surface}/{id}, or None when only position clearing applies."""
    itemSource = str(item.get('siloItemSource') or '')
    progressUpdatedAt = str(item.get('siloProgressUpdatedAt') or '')
    seriesId = str(item.get('grandparentRatingKey') or '')
    containerHubId = str(getattr(getattr(item, 'container', None), 'hubIdentifier', '') or '')

    if (itemSource == 'next_up' or isNextUpRow(containerHubId)) and seriesId:
        return 'next_up', {'series_id': seriesId}
    if progressUpdatedAt:
        return 'continue_watching', {'progress_updated_at': progressUpdatedAt}
    try:
        viewOffset = int(item.get('viewOffset') or 0)
    except (TypeError, ValueError):
        viewOffset = 0
    if seriesId and itemSource not in ('in_progress', 'continue_watching') and not viewOffset:
        return 'next_up', {'series_id': seriesId}
    return None


def dismiss(client, item):
    """Hide a movie or episode from Continue Watching or Next Up; falls back to clearing resume position on older servers."""
    contentId = str(getattr(item, 'ratingKey', '') or '')
    if not contentId:
        return container()
    quotedId = _quoteId(contentId)
    plan = _dismissalFor(item)
    if plan is not None:
        surface, body = plan
        try:
            client.request('PUT', f'/api/v2/home/dismissals/{surface}/{quotedId}', json=body)
            return container()
        except SiloError as e:
            if e.status not in DISMISSAL_UNSUPPORTED:
                raise
    client.request('DELETE', f'/api/v2/progress/{quotedId}/position')
    return container()


def change(client, route, args):
    contentId = args.get('key') or args.get('ratingKey')
    if contentId:
        method, path = ROUTES[route]
        client.request(method, path.format(_quoteId(contentId)))
    return container()
