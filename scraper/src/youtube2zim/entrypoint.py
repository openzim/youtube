#!/usr/bin/env python3
# vim: ai ts=4 sts=4 et sw=4 nu

import argparse
import logging
import os
import sys
from pathlib import Path

from youtube2zim.constants import NAME, SCRAPER, logger
from youtube2zim.scraper import Youtube2Zim


def main():
    parser = argparse.ArgumentParser(
        prog=NAME,
        description="Scraper to create a ZIM file from a Youtube Channel or Playlists",
    )

    # Not used anymore, kept for backward compability till next major release
    # Also remove trick lines 211-217 to not handle this anymore
    parser.add_argument(
        "--type",
        help="Type of collection",
        dest="not_used_anymore",
    )
    parser.add_argument(
        "--id", help="Youtube ID of the collection", required=True, dest="youtube_id"
    )
    parser.add_argument("--api-key", help="Youtube API Token", required=True)
    parser.add_argument(
        "--name",
        help="ZIM name. Used as identifier and filename (date will be appended)",
        required=True,
    )

    parser.add_argument(
        "--format",
        help="Format to download/transcode video to. webm is smaller",
        choices=["mp4", "webm"],
        default="webm",
        dest="video_format",
    )
    quality_group = parser.add_mutually_exclusive_group()
    quality_group.add_argument(
        "--quality",
        help="Quality to re-encode videos with. medium uses the medium webm "
        "preset, with resolution capped at 720p (webm format only)",
        choices=["low", "medium", "high"],
        default="high",
    )
    # Deprecated in favor of --quality, kept for backward compatibility till next
    # major release
    quality_group.add_argument(
        "--low-quality",
        help="Re-encode video using stronger compression (deprecated, use "
        "--quality low instead)",
        action="store_true",
        default=False,
    )
    quality_group.add_argument(
        "--medium-quality",
        help="Re-encode video using medium compression, with resolution capped "
        "at 720p (deprecated, use --quality medium instead)",
        action="store_true",
        default=False,
    )
    parser.add_argument(
        "--all-subtitles",
        help="Include auto-generated subtitles",
        action="store_true",
        default=False,
    )
    parser.add_argument(
        "--pagination",
        help="Number of videos per page",
        type=int,
        dest="nb_videos_per_page",
        default=40,
    )

    parser.add_argument(
        "--output",
        help="Output folder for ZIM file",
        default="/output",
        dest="output_dir",
    )

    parser.add_argument(
        "--tmp-dir",
        help="Path to create temp folder in."
        "Used to temporarily store downloaded files before adding to ZIM",
    )

    parser.add_argument(
        "--zimui-dist",
        type=str,
        help=(
            "Directory containing Vite build output from the Zim UI Vue.JS application"
        ),
        default=os.getenv(
            "YOUTUBE_ZIMUI_DIST",
            str(Path(__file__).parent / "zimui"),
        ),
    )

    parser.add_argument(
        "--zim-file",
        help="ZIM file name (based on --name if not provided). "
        "If used, {period} is replaced with date as of YYYY-MM",
        dest="fname",
    )

    parser.add_argument(
        "--language", help="ISO-639-3 (3 chars) language code of content", default="eng"
    )

    parser.add_argument(
        "--title",
        help="Custom title for your project and ZIM. "
        "Default to Channel name (of first video if playlists)",
    )

    parser.add_argument(
        "--description",
        help="Custom description for your project and ZIM. "
        "Default to Channel name (of first video if playlists)",
    )

    parser.add_argument(
        "--long-description",
        help="Custom long description for your ZIM.",
    )

    parser.add_argument(
        "--creator",
        help="Name of content creator. Defaults to Channel name or “Youtue Channels”",
    )

    parser.add_argument(
        "--publisher", help="Custom publisher name (ZIM metadata)", default="openZIM"
    )

    parser.add_argument(
        "--tags",
        help="List of comma-separated Tags for the ZIM file. "
        "_videos:yes added automatically",
        default="youtube",
    )

    parser.add_argument(
        "--profile",
        help="Custom profile image (path or URL). Squared. "
        "Will be resized to 100x100px",
        dest="profile_image",
    )

    parser.add_argument(
        "--banner",
        help="Custom banner image (path or URL). Will be resized to 1060x175px",
        dest="banner_image",
    )

    parser.add_argument(
        "--main-color",
        help="Custom color. Hex/HTML syntax (#DEDEDE). "
        "Default to main color of profile image.",
    )

    parser.add_argument(
        "--secondary-color",
        help="Custom secondary color. Hex/HTML syntax (#DEDEDE). "
        "Default to secondary color of profile image.",
    )

    parser.add_argument(
        "--debug", help="Enable verbose output", action="store_true", default=False
    )

    parser.add_argument(
        "--concurrency",
        help="Number of concurrent threads to use",
        type=int,
        dest="max_concurrency",
        default=1,
    )

    parser.add_argument(
        "--version",
        help="Display scraper version and exit",
        action="version",
        version=SCRAPER,
    )

    parser.add_argument(
        "--disable-metadata-checks",
        help="Disable validity checks of metadata according to openZIM conventions",
        action="store_true",
        default=False,
    )

    parser.add_argument(
        "--dateafter",
        help="Custom filter to download videos uploaded on or after specified date. "
        "Format: YYYYMMDD or (now|today)[+-][0-9](day|week|month|year)(s)?",
    )

    parser.add_argument(
        "--datebefore",
        help="Custom filter to download videos uploaded on or before specified date. "
        "Format: YYYYMMDD or (now|today)[+-][0-9](day|week|month|year)(s)?",
    )

    """
    skip-reencoding wont play nice with s3_storage,
    s3_storage assumes all videos haave same format,
    which is not assured when skipping reencoding downloads
    """
    mutually_exclusive_group_1 = parser.add_mutually_exclusive_group()

    mutually_exclusive_group_1.add_argument(
        "--optimization-cache",
        help="URL with credentials to S3 for using as optimization cache",
        dest="s3_url_with_credentials",
    )

    parser.add_argument(
        "--use-any-optimized-version",
        help="Use the cached files if present, whatever the version",
        default=False,
        action="store_true",
    )

    parser.add_argument(
        "--stats-filename",
        help="Path to store the progress JSON file to.",
        dest="stats_filename",
    )

    mutually_exclusive_group_1.add_argument(
        "--skip-reencoding",
        help="Skip reencoding downloaded videos, keeping original quality at"
        "the expense of increased final ZIM size and potential codec issues.",
        dest="skip_reencoding",
        action="store_true",
        default=False,
    )

    parser.add_argument(
        "--subtitles-chapters-cache-expiry-days",
        help="Number of days a cached file is allowed to live"
        " before the scraper fetches a fresh copy",
        type=int,
        default=30,
    )

    parser.add_argument(
        "--player-client",
        help="YouTube player client(s) to ask yt-dlp for, comma-separated. "
        "Defaults to yt-dlp's own default. YouTube requires a PO Token for some "
        "clients, see --yt-dlp-extractor-arg to configure a PO token provider.",
        dest="player_client",
    )

    parser.add_argument(
        "--yt-dlp-extractor-arg",
        help="Extractor argument passed to yt-dlp, in its own syntax "
        "IE_KEY:ARG=VALUES, values being a comma-separated list. "
        "Can be used several times. Typically used to configure a PO token "
        "provider, e.g. "
        "`youtubepot-bgutilhttp:base_url=http://127.0.0.1:4416`. See "
        "https://github.com/yt-dlp/yt-dlp/wiki/PO-Token-Guide",
        action="append",
        dest="yt_dlp_extractor_args",
        default=[],
    )

    args = parser.parse_args()
    logger.setLevel(logging.DEBUG if args.debug else logging.INFO)

    try:
        if args.max_concurrency < 1:
            raise ValueError(f"Invalid concurrency value: {args.max_concurrency}")
        scraper = Youtube2Zim(
            **{
                key: value
                for key, value in dict(args._get_kwargs()).items()
                if key != "not_used_anymore"
            }
        )
        return scraper.run()
    except Exception as exc:
        logger.error(f"FAILED. An error occurred: {exc}")
        if args.debug:
            logger.exception(exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
