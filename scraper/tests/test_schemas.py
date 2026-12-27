from youtube2zim.schemas import (
    AudioLanguage,
    Author,
    Channel,
    Config,
    Playlist,
    PlaylistLanguageGroup,
    PlaylistPreview,
    PlaylistVideo,
    Subtitle,
    Subtitles,
    Video,
    VideoPreview,
)


def test_aliases_are_camel_case():
    video = Video(
        id="video-id",
        title="Video title",
        description="Video description",
        author=Author(
            channel_id="channel-id",
            channel_title="Channel title",
            channel_description="Channel description",
            channel_joined_date="2024-01-01",
        ),
        publication_date="2024-01-01",
        video_path="videos/video-id.mp4",
        subtitle_list=[Subtitle(code="en", name="English")],
        audio_language=AudioLanguage(code="en", name="English - English"),
        chapter_list=[],
        duration="00:01:00",
    )

    payload = video.model_dump(by_alias=True)

    assert payload["publicationDate"] == "2024-01-01"
    assert payload["videoPath"] == "videos/video-id.mp4"
    assert payload["subtitleList"] == [{"code": "en", "name": "English"}]
    assert payload["audioLanguage"] == {"code": "en", "name": "English - English"}
    assert payload["chapterList"] == []
    assert "publication_date" not in payload
    assert payload["author"]["channelId"] == "channel-id"
    assert payload["author"]["channelTitle"] == "Channel title"
    assert payload["author"]["channelDescription"] == "Channel description"
    assert payload["author"]["channelJoinedDate"] == "2024-01-01"


def test_aliases_round_trip_snake_case_input():
    playlist = Playlist(
        id="playlist-id",
        slug="playlist-slug",
        author=Author(
            channel_id="channel-id",
            channel_title="Channel title",
            channel_description="Channel description",
            channel_joined_date="2024-01-01",
        ),
        title="Playlist title",
        description="Playlist description",
        publication_date="2024-01-01",
        videos=[
            VideoPreview(
                slug="video-slug",
                id="video-id",
                title="Video title",
                duration="00:01:00",
                audio_language=AudioLanguage(code="fr", name="French - Français"),
                subtitle_list=[Subtitle(code="en", name="English - English")],
            )
        ],
        videos_count=1,
        duration="00:01:00",
    )

    payload = playlist.model_dump(by_alias=True)
    assert payload["videosCount"] == 1
    assert payload["videos"][0]["audioLanguage"] == {
        "code": "fr",
        "name": "French - Français",
    }
    assert payload["videos"][0]["subtitleList"] == [
        {"code": "en", "name": "English - English"}
    ]
    assert Playlist(**playlist.model_dump()).videos_count == 1


def test_language_fields_on_previews_and_channel():
    playlist_preview = PlaylistPreview(
        slug="playlist-slug",
        id="playlist-id",
        title="Playlist title",
        videos_count=1,
        main_video_slug="video-slug",
        duration="00:01:00",
        language_groups=[
            PlaylistLanguageGroup(
                audio_language="en",
                subtitle_languages=["en", "fr"],
                videos=[PlaylistVideo(slug="video-slug", duration="00:01:00")],
            )
        ],
    )
    channel = Channel(
        id="channel-id",
        title="Channel title",
        description="Channel description",
        channel_name="Channel name",
        channel_description="Channel description",
        joined_date="2024-01-01",
        playlist_count=1,
        audio_languages=[AudioLanguage(code="en", name="English - English")],
        subtitle_languages=[Subtitle(code="fr", name="French - Français")],
    )

    assert playlist_preview.model_dump(by_alias=True)["languageGroups"] == [
        {
            "audioLanguage": "en",
            "subtitleLanguages": ["en", "fr"],
            "videos": [{"slug": "video-slug", "duration": "00:01:00"}],
        }
    ]
    channel_payload = channel.model_dump(by_alias=True)
    assert channel_payload["audioLanguages"] == [
        {"code": "en", "name": "English - English"}
    ]
    assert channel_payload["subtitleLanguages"] == [
        {"code": "fr", "name": "French - Français"}
    ]


def test_optional_fields_keep_camel_case_aliases():
    subtitles = Subtitles(subtitles=[Subtitle(code="fr", name="French")])
    config = Config(main_color=None, secondary_color="#ffffff")

    assert subtitles.model_dump(by_alias=True) == {
        "subtitles": [{"code": "fr", "name": "French"}]
    }
    assert config.model_dump(by_alias=True) == {
        "mainColor": None,
        "secondaryColor": "#ffffff",
    }
