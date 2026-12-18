"""
Silo answers for silonet tests, in the shape of /api/v2/openapi.json (Silo API 2): catalog cards, seasons, episodes
and pages. Every title, name and id here is made up.
"""

from silonet.client import Credentials, DeviceIdentity, SiloClient
from silonet.server import SiloServer

from lib.silo import StoredServer

from .silonet_fakes import RoutedSession

BASE = 'http://silo.lan:8090'
DEVICE = DeviceIdentity('dev1', 'Living room', 'kodi', '2.0.1')


def make_server(routes=None, **credentials):
    """A SiloServer for profile p1 whose requests the returned RoutedSession answers."""
    session = RoutedSession(BASE, routes)
    values = {'accessToken': 'A1', 'profileId': 'p1'}
    values.update(credentials)
    client = SiloClient(BASE, DEVICE, Credentials(**values), session=session)
    return SiloServer(StoredServer(BASE, 'srv-1', 'Home Silo'), client), session


def card(content_id, kind, title, **extra):
    return dict(
        {'content_id': content_id, 'type': kind, 'title': title, 'poster_url': f'/api/v2/artwork/{content_id}/p.x'},
        **extra,
    )


def movie(n, title=None, **extra):
    return card(f'movie-{n}', 'movie', title or f'Film {n}', **dict({'year': 2000 + n % 20, 'runtime': 100}, **extra))


def series(n, title=None, **extra):
    return card(f'series-{n}', 'series', title or f'Show {n}', **extra)


def season(series_n, number, watched=0, unplayed=10, **extra):
    return dict(
        {
            'content_id': f'season-{series_n}-{number}',
            'season_number': number,
            'title': f'Season {number}',
            'episode_count': watched + unplayed,
            'poster_url': f'/api/v2/artwork/season-{series_n}-{number}/p.x',
            'user_data': {'watched_count': watched, 'unplayed_count': unplayed},
        },
        **extra,
    )


def episode_file(file_id, resolution='1080p', **extra):
    return dict(
        {
            'file_id': file_id,
            'resolution': resolution,
            'codec_video': 'h264',
            'audio_channels': 6,
            'container': 'mkv',
            'file_size': 1_500_000_000,
        },
        **extra,
    )


def episode(series_n, season_number, number, **extra):
    content_id = f'episode-{series_n}-{season_number}-{number}'
    return dict(
        {
            'content_id': content_id,
            'episode_number': number,
            'season_number': season_number,
            'title': f'Episode {number}',
            'runtime': 45,
            'still_url': f'/api/v2/artwork/{content_id}/still.x',
            'files': [episode_file(f'f-{content_id}')],
        },
        **extra,
    )


def page(items, has_more=False, next_cursor='', **extra):
    """A cursor-paged list (PageInfo), as the watchlist, favorites and catalog answer."""
    return dict({'items': items, 'page': {'has_more': has_more, 'next_cursor': next_cursor}}, **extra)
