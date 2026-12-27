"""
A show's seasons and a season's episodes from Silo, as the Plex children plexnet lists: Show.seasons() and
Season.episodes() (their key, /library/metadata/<id>/children) and Show.episodes() (/library/metadata/<id>/allLeaves).
Silo answers a series' seasons from /catalog/series/{id}/seasons and a season's episodes from
/catalog/items/{season id}/episodes; the item's own detail says which of the two it is and names the show.
"""

from .detail import fileMediaElement, seriesLogo, setSeason
from .items import container, itemElement


def item(client, contentId):
    return client.request('GET', f'/api/v2/catalog/items/{contentId}') or {}


def seasons(client, seriesId):
    return (client.request('GET', f'/api/v2/catalog/series/{seriesId}/seasons') or {}).get('items') or []


def episodes(client, seasonId):
    return (client.request('GET', f'/api/v2/catalog/items/{seasonId}/episodes') or {}).get('items') or []


def showOf(detail):
    """The show a series' or a season's detail names, as an episode's grandparent."""
    if detail.get('type') == 'series':
        show = {
            'series_id': detail.get('content_id'),
            'series_title': detail.get('title'),
            'series_poster_url': detail.get('poster_url'),
            'backdrop_url': detail.get('backdrop_url'),
        }
        series_backdrop = detail.get('backdrop_url')
    else:
        show = {
            'series_id': detail.get('series_id'),
            'series_title': detail.get('series_title'),
            'backdrop_url': detail.get('backdrop_url'),
        }
        series_backdrop = detail.get('series_backdrop_url') or detail.get('backdrop_url')
    if series_backdrop:
        show['series_backdrop_url'] = series_backdrop
    if detail.get('logo_url'):
        show['logo_url'] = detail['logo_url']
    return show


def seasonElements(series, rows):
    """A series' seasons (SeasonCollection's items) as Plex season <Directory>s."""
    show = showOf(series)
    elements = []
    for row in rows:
        element = itemElement(
            {**row, **show, 'type': 'season', 'logo_url': row.get('logo_url') or show.get('logo_url')}
        )
        if element is not None:
            if row.get('overview'):
                element.set('summary', row['overview'])
            if show.get('series_poster_url'):
                element.set('parentThumb', show['series_poster_url'])
            elements.append(element)
    return elements


def episodeElements(show, season, rows):
    """A season's episodes (EpisodeCollection's items) as Plex episode <Video>s, each with its season and show, its
    still as its thumb and its files as Media."""
    elements = []
    for row in rows:
        element = itemElement(
            {
                **row,
                **show,
                'type': 'episode',
                'poster_url': row.get('still_url'),
                'logo_url': row.get('logo_url') or show.get('logo_url'),
            }
        )
        if element is None:
            continue
        setSeason(element, season)
        if row.get('overview'):
            element.set('summary', row['overview'])
        element.extend(fileMediaElement(file) for file in row.get('files') or [])
        elements.append(element)
    return elements


def children(client, contentId):
    """/library/metadata/<id>/children: a series' seasons or a season's episodes; nothing for other items."""
    detail = item(client, contentId)
    if detail.get('type') == 'series':
        return container(seasonElements(detail, seasons(client, contentId)))
    if detail.get('type') == 'season':
        show = showOf(detail)
        if not show.get('logo_url'):
            logo = seriesLogo(client, show.get('series_id'))
            if logo:
                show['logo_url'] = logo
        return container(episodeElements(show, detail, episodes(client, contentId)))
    return container()


def allLeaves(client, contentId, offset=None, limit=None):
    """/library/metadata/<series id>/allLeaves: every episode of a show, season by season; a page (offset, limit) is
    cut from them and totalSize says how many there are."""
    detail = item(client, contentId)
    if detail.get('type') != 'series':
        return container()
    show = showOf(detail)
    leaves = []
    for season in seasons(client, contentId):
        if season.get('content_id'):
            leaves.extend(episodeElements(show, season, episodes(client, season['content_id'])))
    start = offset or 0
    page = [] if limit == 0 else leaves[start : None if limit is None else start + limit]
    return container(page, totalSize=len(leaves))


def seasonByNumber(client, seriesId, number):
    """/library/metadata/<series id>/season/<num>: an episode tile's season (silonet.items), from
    /catalog/series/{id}/seasons/{num}."""
    row = client.request('GET', f'/api/v2/catalog/series/{seriesId}/seasons/{number}') or {}
    if not row.get('content_id'):
        return container()
    series = {'type': 'series', 'content_id': seriesId}
    if not row.get('logo_url'):
        logo = seriesLogo(client, seriesId)
        if logo:
            series['logo_url'] = logo
    return container(seasonElements(series, [row]))
