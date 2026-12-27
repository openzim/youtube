from humps import camelize
from pydantic import BaseModel, ConfigDict, Field


class CamelModel(BaseModel):
    """Model to transform Python snake_case into JSON camelCase."""

    model_config = ConfigDict(alias_generator=camelize, populate_by_name=True)


class Author(CamelModel):
    channel_id: str
    channel_title: str
    channel_description: str
    channel_joined_date: str
    profile_path: str | None = None
    banner_path: str | None = None


class Subtitle(CamelModel):
    """Class to serialize data about a YouTube video subtitle."""

    code: str
    name: str


class AudioLanguage(CamelModel):
    """Class to serialize data about the audio language of a YouTube video."""

    code: str
    name: str


class Chapter(CamelModel):
    """Class to serialize data about YouTube Video chapter"""

    start_time: float | int
    end_time: float | int
    title: str


class Subtitles(CamelModel):
    """Class to serialize data about a list of YouTube video subtitles."""

    subtitles: list[Subtitle]


class Video(CamelModel):
    """Class to serialize data about a YouTube video."""

    id: str
    title: str
    description: str
    author: Author
    publication_date: str
    video_path: str
    thumbnail_path: str | None = None
    subtitle_path: str | None = None
    subtitle_list: list[Subtitle]
    audio_language: AudioLanguage | None = None
    chapters_path: str | None = None
    chapter_list: list[Chapter]
    duration: str


class VideoPreview(CamelModel):
    """Class to serialize data about a YouTube video for preview."""

    slug: str
    id: str
    title: str
    thumbnail_path: str | None = None
    duration: str
    audio_language: AudioLanguage | None = None
    subtitle_list: list[Subtitle] = Field(default_factory=list)


class PlaylistVideo(CamelModel):
    """Reference to a video in a playlist language group."""

    slug: str
    duration: str


class PlaylistLanguageGroup(CamelModel):
    """Videos of a playlist sharing the same audio and subtitle languages.

    Only codes are needed there since language names are in the channel
    catalogs; durations allow filtering playlist cards on the client side.
    Grouping keeps the playlist preview compact when many videos share the
    same languages.
    """

    audio_language: str | None = None
    subtitle_languages: list[str] = Field(default_factory=list)
    videos: list[PlaylistVideo] = Field(default_factory=list)


class Playlist(CamelModel):
    """Class to serialize data about a YouTube playlist."""

    id: str
    slug: str
    author: Author
    title: str
    description: str
    publication_date: str
    thumbnail_path: str | None = None
    videos: list[VideoPreview]
    videos_count: int
    duration: str


class PlaylistPreview(CamelModel):
    """Class to serialize data about a YouTube playlist for preview."""

    slug: str
    id: str
    title: str
    thumbnail_path: str | None = None
    videos_count: int
    main_video_slug: str
    duration: str
    language_groups: list[PlaylistLanguageGroup] = Field(default_factory=list)


class Playlists(CamelModel):
    """Class to serialize data about a list of YouTube playlists."""

    playlists: list[PlaylistPreview]


class HomePlaylists(CamelModel):
    """Class to serialize data about a list of YouTube playlists."""

    playlists: list[Playlist]


class Channel(CamelModel):
    """Class to serialize data about a YouTube channel."""

    id: str
    title: str
    description: str
    channel_name: str
    channel_description: str
    profile_path: str | None = None
    banner_path: str | None = None
    joined_date: str
    first_playlist: str | None = None
    user_long_uploads_playlist: str | None = None
    user_short_uploads_playlist: str | None = None
    user_lives_playlist: str | None = None
    playlist_count: int
    audio_languages: list[AudioLanguage] = Field(default_factory=list)
    subtitle_languages: list[Subtitle] = Field(default_factory=list)


class Config(CamelModel):
    """Class to serialize configuration data for the ZIM UI."""

    main_color: str | None
    secondary_color: str | None
