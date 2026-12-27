"""
Jellyfin answers for the jellynet tests, in the shape a Jellyfin 12.4 server sends them (BaseItemDto,
MediaSourceInfo, MediaStream, ChapterInfo, TrickplayInfoDto). Field names and value types follow a live server's
answers; every title, name, path and ID here is made up.
"""

from jellynet.client import ClientIdentity, JellyfinClient
from jellynet.server import JellyfinServer

from lib.jellyfin import StoredServer

from .jellynet_fakes import RoutedSession

BASE = 'http://jellyfin.lan:8096'
IDENTITY = ClientIdentity('UM4K', '2.0.1', 'Living room', 'device-uuid-1')
TICKS_PER_SECOND = 10_000_000


def jid(number):
    """A Jellyfin item ID (32 hex digits)."""
    return f'{number:032x}'


def ticks(seconds):
    return int(seconds * TICKS_PER_SECOND)


def make_server(routes=None, version='12.4.0', token='T1'):
    """A JellyfinServer whose HTTP goes to a RoutedSession; returns (server, session)."""
    session = RoutedSession(BASE, routes)
    client = JellyfinClient(BASE, IDENTITY, token=token, username='alice', session=session)
    server = JellyfinServer(StoredServer(BASE, 'srv-1', 'Home Jellyfin'), client)
    server.rawVersion = version
    return server, session


def page(items, total=None):
    """A BaseItemDtoQueryResult."""
    return {'Items': list(items), 'TotalRecordCount': len(items) if total is None else total, 'StartIndex': 0}


def user_data(played=False, position_seconds=0, play_count=0, favorite=False, **extra):
    data = {
        'PlaybackPositionTicks': ticks(position_seconds),
        'PlayCount': play_count,
        'IsFavorite': favorite,
        'Played': played,
    }
    data.update(extra)
    return data


def video_stream(index=0, **extra):
    stream = {
        'Codec': 'hevc',
        'ColorSpace': 'bt2020nc',
        'ColorTransfer': 'smpte2084',
        'ColorPrimaries': 'bt2020',
        'VideoRange': 'HDR',
        'VideoRangeType': 'HDR10',
        'DisplayTitle': '4K HEVC HDR10',
        'BitRate': 30_000_000,
        'BitDepth': 10,
        'IsDefault': True,
        'IsForced': False,
        'IsHearingImpaired': False,
        'Height': 2160,
        'Width': 3840,
        'AverageFrameRate': 23.976025,
        'RealFrameRate': 23.976025,
        'Profile': 'Main 10',
        'Type': 'Video',
        'AspectRatio': '16:9',
        'Index': index,
        'IsExternal': False,
        'PixelFormat': 'yuv420p10le',
        'Level': 150,
    }
    stream.update(extra)
    return stream


def audio_stream(index, language='eng', **extra):
    stream = {
        'Codec': 'dts',
        'Language': language,
        'DisplayTitle': 'English - DTS-HD MA - 5.1 - Default',
        'ChannelLayout': '5.1',
        'BitRate': 3_500_000,
        'Channels': 6,
        'SampleRate': 48000,
        'IsDefault': False,
        'IsForced': False,
        'IsHearingImpaired': False,
        'Profile': 'DTS-HD MA',
        'Type': 'Audio',
        'Index': index,
        'IsExternal': False,
    }
    stream.update(extra)
    return stream


def subtitle_stream(index, language='eng', **extra):
    stream = {
        'Codec': 'subrip',
        'Language': language,
        'DisplayTitle': 'English - SUBRIP',
        'IsDefault': False,
        'IsForced': False,
        'IsHearingImpaired': False,
        'Type': 'Subtitle',
        'Index': index,
        'IsExternal': False,
        'IsTextSubtitleStream': True,
        'SupportsExternalStream': True,
    }
    stream.update(extra)
    return stream


def media_source(source_id, streams, seconds=6000, **extra):
    source = {
        'Protocol': 'File',
        'Id': source_id,
        'Path': f'/media/movies/Sample/{source_id}.mkv',
        'Type': 'Default',
        'Container': 'mkv',
        'Size': 26904003318,
        'Name': 'Sample',
        'IsRemote': False,
        'RunTimeTicks': ticks(seconds),
        'SupportsDirectPlay': True,
        'SupportsDirectStream': True,
        'SupportsTranscoding': True,
        'VideoType': 'VideoFile',
        'MediaStreams': list(streams),
        'Bitrate': 34_000_000,
        'DefaultAudioStreamIndex': 1,
        'HasSegments': True,
    }
    source.update(extra)
    return source


def movie(item_id, name='Sample Movie', seconds=6000, **extra):
    dto = {
        'Name': name,
        'ServerId': 'srv-1',
        'Id': item_id,
        'DateCreated': '2026-05-25T06:28:46.0611276Z',
        'PremiereDate': '2024-07-10T00:00:00.0000000Z',
        'OfficialRating': 'PG-13',
        'Overview': 'A made-up film.',
        'Taglines': ['A made-up tagline.'],
        'Genres': ['Action', 'Adventure'],
        'CommunityRating': 6.7,
        'CriticRating': 75,
        'ProductionYear': 2024,
        'ProviderIds': {'Imdb': 'tt0000001', 'Tmdb': '1'},
        'IsFolder': False,
        'Type': 'Movie',
        'RunTimeTicks': ticks(seconds),
        'UserData': user_data(),
        'ImageTags': {'Primary': 'p-tag', 'Logo': 'logo-tag'},
        'BackdropImageTags': ['b-tag'],
        'LocationType': 'FileSystem',
        'MediaType': 'Video',
    }
    dto.update(extra)
    return dto


def series(item_id, name='Sample Show', **extra):
    dto = {
        'Name': name,
        'ServerId': 'srv-1',
        'Id': item_id,
        'DateCreated': '2026-05-25T06:28:46.0611276Z',
        'PremiereDate': '2019-01-01T00:00:00.0000000Z',
        'Overview': 'A made-up show.',
        'ProductionYear': 2019,
        'IsFolder': True,
        'Type': 'Series',
        'ChildCount': 2,
        'RecursiveItemCount': 20,
        'UserData': user_data(UnplayedItemCount=15),
        'ImageTags': {'Primary': 'sp-tag'},
        'BackdropImageTags': ['sb-tag'],
    }
    dto.update(extra)
    return dto


def season(item_id, series_id, number, **extra):
    dto = {
        'Name': f'Season {number}',
        'ServerId': 'srv-1',
        'Id': item_id,
        'IndexNumber': number,
        'IsFolder': True,
        'Type': 'Season',
        'SeriesId': series_id,
        'SeriesName': 'Sample Show',
        'SeriesPrimaryImageTag': 'sp-tag',
        'ChildCount': 10,
        'UserData': user_data(UnplayedItemCount=4),
        'ImageTags': {'Primary': f'season-{number}-tag'},
    }
    dto.update(extra)
    return dto


def episode(item_id, series_id, season_id, number, season_number=1, seconds=2700, **extra):
    dto = {
        'Name': f'Episode {number}',
        'ServerId': 'srv-1',
        'Id': item_id,
        'Overview': 'A made-up episode.',
        'IndexNumber': number,
        'ParentIndexNumber': season_number,
        'IsFolder': False,
        'Type': 'Episode',
        'RunTimeTicks': ticks(seconds),
        'SeriesId': series_id,
        'SeriesName': 'Sample Show',
        'SeasonId': season_id,
        'SeasonName': f'Season {season_number}',
        'SeriesPrimaryImageTag': 'sp-tag',
        'UserData': user_data(),
        'ImageTags': {'Primary': f'ep-{number}-tag'},
        'ParentBackdropItemId': series_id,
        'ParentBackdropImageTags': ['sb-tag'],
    }
    dto.update(extra)
    return dto


def boxset(item_id, name='Sample Collection', **extra):
    dto = {
        'Name': name,
        'ServerId': 'srv-1',
        'Id': item_id,
        'IsFolder': True,
        'Type': 'BoxSet',
        'ChildCount': 3,
        'UserData': user_data(),
        'ImageTags': {'Primary': 'bs-tag'},
    }
    dto.update(extra)
    return dto


def view(item_id, name, collection_type=None, **extra):
    """A library as GET /UserViews lists it; a mixed library of films and shows has no CollectionType."""
    dto = {'Name': name, 'ServerId': 'srv-1', 'Id': item_id, 'Type': 'CollectionFolder', 'IsFolder': True}
    if collection_type:
        dto['CollectionType'] = collection_type
    dto.update(extra)
    return dto


def mixed_library_latest():
    """A mixed library's newest items in date order: 60 episodes of 10 shows (6 each), then 15 films."""
    shows = [('show', n // 6, series(jid(200 + n // 6), f'Show {n // 6}')) for n in range(60)]
    return shows + [('film', n, movie(jid(300 + n), f'Film {n}')) for n in range(15)]


def grouped_latest(raw):
    """/Items/Latest as Jellyfin answers it for a film or mixed library: it cuts the newest limit * 5 items, then groups
    episodes into their show (UserViewManager.GetItemsForLatestItems), so the answer can be shorter than limit."""

    def answer(params):
        cards = {}
        for kind, key, item in raw[: params['limit'] * 5]:
            cards.setdefault((kind, key), item)
        return list(cards.values())[: params['limit']]

    return answer
