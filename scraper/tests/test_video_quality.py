"""Tests for the video quality / re-encoding preset selection"""

import pytest
from zimscraperlib.video.presets import (
    VideoMp4High,
    VideoMp4Low,
    VideoWebmHigh,
    VideoWebmLow,
    VideoWebmMedium,
)

from youtube2zim.scraper import Youtube2Zim


def build_scraper(tmp_path, **kwargs):
    """a Youtube2Zim instance, without running anything"""

    defaults = {
        "youtube_id": "UCtest",
        "api_key": "dummy",
        "video_format": "webm",
        "low_quality": False,
        "medium_quality": False,
        "nb_videos_per_page": 40,
        "all_subtitles": False,
        "output_dir": str(tmp_path / "output"),
        "zimui_dist": str(tmp_path / "zimui"),
        "fname": "test.zim",
        "debug": False,
        "tmp_dir": str(tmp_path / "tmp"),
        "max_concurrency": 1,
        "language": "eng",
        "tags": "youtube",
        "dateafter": None,
        "use_any_optimized_version": False,
        "s3_url_with_credentials": None,
        "publisher": "openZIM",
        "disable_metadata_checks": True,
        "stats_filename": None,
        "skip_reencoding": False,
        "subtitles_chapters_cache_expiry_days": 30,
    }
    defaults.update(kwargs)
    return Youtube2Zim(**defaults)


@pytest.mark.parametrize(
    "video_format,low_quality,medium_quality,expected_quality,expected_preset",
    [
        pytest.param("webm", False, False, "high", VideoWebmHigh, id="webm-default"),
        pytest.param("webm", True, False, "low", VideoWebmLow, id="webm-low"),
        pytest.param("webm", False, True, "medium", VideoWebmMedium, id="webm-medium"),
        pytest.param("mp4", False, False, "high", VideoMp4High, id="mp4-default"),
        pytest.param("mp4", True, False, "low", VideoMp4Low, id="mp4-low"),
    ],
)
def test_video_preset_selection(
    tmp_path,
    video_format,
    low_quality,
    medium_quality,
    expected_quality,
    expected_preset,
):
    scraper = build_scraper(
        tmp_path,
        video_format=video_format,
        low_quality=low_quality,
        medium_quality=medium_quality,
    )

    assert scraper.video_quality == expected_quality
    assert isinstance(scraper.get_video_preset(), expected_preset)


def test_medium_quality_is_not_available_for_mp4(tmp_path):
    """there is no medium mp4 preset in zimscraperlib, we must fail early"""

    with pytest.raises(ValueError, match="only available for the webm video format"):
        build_scraper(tmp_path, video_format="mp4", medium_quality=True)
