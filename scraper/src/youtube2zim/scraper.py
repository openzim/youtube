#!/usr/bin/env python3
# vim: ai ts=4 sts=4 et sw=4 nu

"""
create project on Google Developer console
Add Youtube Data API v3 to it
Create credentials (Other non-UI, Public Data)
"""

import concurrent.futures
import datetime as dt
import functools
import json
import re
import shutil
import subprocess
import tempfile
from gettext import gettext as _
from pathlib import Path

import isodate
import yt_dlp
import yt_dlp.utils
from kiwixstorage import KiwixStorage
from pif import get_public_ip
from schedule import every, run_pending
from zimscraperlib.download import stream_file
from zimscraperlib.i18n import NotFoundError, get_language
from zimscraperlib.image.conversion import convert_image
from zimscraperlib.image.presets import WebpHigh
from zimscraperlib.image.probing import get_colors, is_hex_color
from zimscraperlib.image.transformation import resize_image
from zimscraperlib.inputs import compute_descriptions
from zimscraperlib.typing import Callback
from zimscraperlib.video.presets import (
    VideoMp4High,
    VideoMp4Low,
    VideoWebmHigh,
    VideoWebmLow,
    VideoWebmMedium,
)
from zimscraperlib.zim import Creator, metadata
from zimscraperlib.zim.filesystem import validate_file_creatable
from zimscraperlib.zim.indexing import IndexData

from youtube2zim.constants import (
    ROOT_DIR,
    SCRAPER,
    YOUTUBE,
    YOUTUBE_LANG_MAP,
    logger,
)
from youtube2zim.processing import (
    find_video_in_dir,
    post_process_video,
    process_thumbnail,
)
from youtube2zim.schemas import (
    AudioLanguage,
    Author,
    Channel,
    Chapter,
    Config,
    HomePlaylists,
    Playlist,
    PlaylistLanguageGroup,
    PlaylistPreview,
    Playlists,
    PlaylistVideo,
    Subtitle,
    Subtitles,
    Video,
    VideoPreview,
)
from youtube2zim.utils import (
    clean_text,
    delete_callback,
    get_slug,
    load_json,
    load_mandatory_json,
    parse_extractor_args,
    save_json,
)
from youtube2zim.youtube import (
    credentials_ok,
    extract_playlists_details_from,
    get_channel_json,
    get_videos_authors_info,
    get_videos_json,
    save_channel_branding,
    skip_deleted_videos,
    skip_non_public_videos,
    skip_outofrange_videos,
)


def language_name(code: str) -> str:
    """Display name of a language code, falling back to the code itself."""
    try:
        try:
            language = get_language(YOUTUBE_LANG_MAP.get(code, code))
        except NotFoundError:
            code_simplified = re.sub(r"^([a-z]{2})-.+$", r"\1", code)
            language = get_language(
                YOUTUBE_LANG_MAP.get(code_simplified, code_simplified)
            )
    except Exception:
        logger.warning(f"Failed to get language details for {code}")
        return code
    if not language:
        logger.warning(f"Empty language details retrieved for {code}")
        return code
    return f"{language.english} - {language.query}"


class Youtube2Zim:
    def __init__(
        self,
        youtube_id,
        api_key,
        video_format,
        low_quality,
        medium_quality,
        nb_videos_per_page,
        all_subtitles,
        output_dir,
        zimui_dist,
        fname,
        debug,
        tmp_dir,
        max_concurrency,
        language,
        tags,
        dateafter,
        use_any_optimized_version,
        s3_url_with_credentials,
        publisher,
        disable_metadata_checks,
        stats_filename,
        skip_reencoding,
        subtitles_chapters_cache_expiry_days,
        player_client=None,
        yt_dlp_extractor_args=None,
        title=None,
        description=None,
        long_description=None,
        creator=None,
        name=None,
        profile_image=None,
        banner_image=None,
        main_color=None,
        secondary_color=None,
        datebefore=None,
    ):
        # data-retrieval info
        self.youtube_id = youtube_id
        self.api_key = api_key
        self.dateafter = dateafter
        self.datebefore = datebefore
        self.video_date_range = yt_dlp.utils.DateRange()

        # video-encoding info
        self.video_format = video_format
        self.low_quality = low_quality
        self.medium_quality = medium_quality
        if self.medium_quality and self.video_format != "webm":
            raise ValueError(
                "Medium quality is only available for the webm video format, "
                f"not {self.video_format}"
            )
        if self.low_quality:
            self.video_quality = "low"
        elif self.medium_quality:
            self.video_quality = "medium"
        else:
            self.video_quality = "high"
        self.videos_zim_path = {}

        # options & zim params
        self.nb_videos_per_page = nb_videos_per_page
        self.all_subtitles = all_subtitles
        self.fname = fname
        self.language = language
        self.tags = [t.strip() for t in tags.split(",")]
        self.title = title
        self.description = description
        self.long_description = long_description
        self.creator = creator
        self.publisher = publisher
        self.name = name
        self.profile_image = profile_image
        self.banner_image = banner_image
        self.main_color = main_color
        self.secondary_color = secondary_color
        self.disable_metadata_checks = disable_metadata_checks
        self.skip_reencoding = skip_reencoding

        self.subtitles_chapters_cache_expiry_seconds = (
            subtitles_chapters_cache_expiry_days * 86400
        )

        # yt-dlp customisation, used for PO token providers amongst others
        self.extractor_args = parse_extractor_args(yt_dlp_extractor_args)
        if player_client:
            clients = [
                client.strip() for client in player_client.split(",") if client.strip()
            ]
            if not clients:
                raise ValueError(
                    f"Invalid player client value: `{player_client}`. "
                    "Expected a comma-separated list of YouTube player clients"
                )
            if "player_client" in self.extractor_args.get("youtube", {}):
                logger.warning(
                    "Ignoring youtube:player_client from --yt-dlp-extractor-arg "
                    "in favour of --player-client"
                )
            self.extractor_args.setdefault("youtube", {})["player_client"] = clients
        if self.extractor_args:
            # values are withheld on purpose: they can hold a PO token
            logger.info(
                f"Using custom yt-dlp extractor arguments for: "
                f"{', '.join(sorted(self.extractor_args))}"
            )
            logger.debug(f"yt-dlp extractor arguments: {self.extractor_args}")

        metadata.APPLY_RECOMMENDATIONS = not self.disable_metadata_checks

        if not self.disable_metadata_checks:
            # Validate ZIM metadata early so that we do not waste time doing operations
            # for a scraper which will fail anyway in the end
            if self.tags:
                metadata.TagsMetadata(self.tags)
            if self.title:
                metadata.TitleMetadata(self.title)
            if self.description:
                metadata.DescriptionMetadata(self.description)
            if self.long_description:
                metadata.LongDescriptionMetadata(self.long_description)

        # directory setup
        self.output_dir = Path(output_dir).expanduser().resolve()
        if tmp_dir:
            tmp_dir = Path(tmp_dir).expanduser().resolve()
            tmp_dir.mkdir(parents=True, exist_ok=True)
        self.build_dir = Path(tempfile.mkdtemp(dir=tmp_dir))
        self.zimui_dist = Path(zimui_dist)

        # process-related
        self.playlists = []
        self.user_long_uploads_playlist_id = None
        self.user_short_uploads_playlist_id = None
        self.user_lives_playlist_id = None
        self.videos_ids = []
        self.video_ids_count = 0
        self.videos_processed = 0
        self.main_channel_id = None  # use for branding

        # debug/devel options
        self.debug = debug
        self.max_concurrency = max_concurrency

        # update youtube credentials store
        YOUTUBE.build_dir = self.build_dir
        YOUTUBE.api_key = self.api_key
        YOUTUBE.cache_dir = self.cache_dir

        # Optimization-cache
        self.s3_url_with_credentials = s3_url_with_credentials
        self.use_any_optimized_version = use_any_optimized_version
        self.s3_storage = None

        # scraper progess
        self.stats_path = None
        if stats_filename:
            self.stats_path = Path(stats_filename).expanduser()
            self.stats_path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def root_dir(self):
        return ROOT_DIR

    @property
    def channels_dir(self):
        return self.build_dir.joinpath("channels")

    @property
    def cache_dir(self):
        return self.build_dir.joinpath("cache")

    @property
    def subtitles_cache_dir(self):
        return self.cache_dir.joinpath("subtitles")

    @property
    def chapters_cache_dir(self):
        return self.cache_dir.joinpath("chapters")

    @property
    def videos_dir(self):
        return self.build_dir.joinpath("videos")

    @property
    def profile_path(self):
        return self.build_dir.joinpath("profile.jpg")

    @property
    def banner_path(self):
        return self.build_dir.joinpath("banner.jpg")

    @property
    def is_single_channel(self):
        return len({pl.creator_id for pl in self.playlists}) == 1

    def run(self):
        """execute the scraper step by step"""

        try:
            # first report => creates a file with appropriate structure
            self.report_progress()

            # validate date range inputs
            self.validate_date_range_input()

            if not self.name:
                raise Exception("name is mandatory")
            period = dt.date.today().strftime("%Y-%m")
            self.fname = (
                self.fname.format(period=period)
                if self.fname
                else f"{self.name}_{period}.zim"
            )

            # check that we can create a ZIM file in the output directory
            validate_file_creatable(self.output_dir, self.fname)

            # check that build_dir is correct
            if not self.build_dir.exists() or not self.build_dir.is_dir():
                raise OSError(f"Incorrect build_dir: {self.build_dir}")

            logger.info(f"starting youtube scraper for {self.youtube_id}")
            logger.info(f"preparing build folder at {self.build_dir.resolve()}")
            self.prepare_build_folder()

            logger.info("testing Youtube credentials")
            if not credentials_ok():
                raise ValueError(
                    "Unable to connect to Youtube API v3. check `API_KEY`."
                )

            if self.s3_url_with_credentials and not self.s3_credentials_ok():
                raise ValueError(
                    "Unable to connect to Optimization Cache. Check its URL."
                )

            # fail early if supplied branding files are missing
            self.check_branding_values()

            logger.info("compute playlists list to retrieve")
            self.extract_playlists()

            logger.info(
                ".. {} playlists:\n   {}".format(
                    len(self.playlists),
                    "\n   ".join([p.playlist_id for p in self.playlists]),
                )
            )

            logger.info("compute list of videos")
            self.extract_videos_list()

            self.video_ids_count = len(self.videos_ids)
            nb_videos_msg = f".. {self.video_ids_count} videos"
            if self.dateafter or self.datebefore:
                nb_videos_msg += f" in date range: {self.video_date_range}"
            logger.info(f"{nb_videos_msg}.")

            # set a timer to report progress only every 10 seconds
            every(10).seconds.do(self.report_progress)

            logger.info("update general metadata")
            self.update_metadata()

            if not self.title:
                raise Exception("title is mandatory")
            if not self.description:
                raise Exception("description is mandatory")
            if not self.creator:
                raise Exception("creator is mandatory")

            # check that illustration is correct
            illustration = "favicon.png"
            illustration_path = self.build_dir / illustration
            if not illustration_path.exists() or not illustration_path.is_file():
                raise OSError(
                    f"Incorrect illustration: {illustration} ({illustration_path})"
                )
            with open(illustration_path, "rb") as fh:
                illustration_data = fh.read()

            logger.info("building ZIM file")
            self.zim_file = Creator(
                filename=self.output_dir / self.fname,
                main_path="index.html",
                ignore_duplicates=True,
            )
            self.zim_file.config_metadata(
                metadata.StandardMetadataList(
                    Name=metadata.NameMetadata(self.name),
                    Title=metadata.TitleMetadata(self.title),
                    Publisher=metadata.PublisherMetadata(self.publisher),
                    Date=metadata.DateMetadata(dt.datetime.now(tz=dt.UTC).date()),
                    Creator=metadata.CreatorMetadata(self.creator),
                    Description=metadata.DescriptionMetadata(self.description),
                    LongDescription=(
                        metadata.LongDescriptionMetadata(self.long_description)
                        if self.long_description
                        else None
                    ),
                    Language=metadata.LanguageMetadata(self.language),
                    Tags=(metadata.TagsMetadata(self.tags) if self.tags else None),
                    Scraper=metadata.ScraperMetadata(SCRAPER),
                    Illustration_48x48_at_1=metadata.DefaultIllustrationMetadata(
                        illustration_data
                    ),
                ),
            )
            self.zim_file.start()

            logger.debug(f"Preparing zimfile at {self.zim_file.filename}")

            logger.info("add main channel branding to ZIM")
            self.add_main_channel_branding_to_zim()

            logger.debug(f"add zimui files from {self.zimui_dist}")
            self.add_zimui()

            # download videos (and recompress)
            logger.info(
                "downloading all videos, subtitles and thumbnails "
                f"(concurrency={self.max_concurrency})"
            )
            logger.info(f"  format: {self.video_format}")
            logger.info(f"  quality: {self.video_quality}")
            logger.info(f"  generated-subtitles: {self.all_subtitles}")
            if self.s3_storage:
                logger.info(
                    f"  using cache: {self.s3_storage.url.netloc} "
                    f"with bucket: {self.s3_storage.bucket_name}"
                )
            succeeded, failed = self.download_video_files(
                max_concurrency=self.max_concurrency
            )
            if failed:
                logger.error(f"{len(failed)} video(s) failed to download: {failed}")
                if len(failed) >= len(succeeded):
                    logger.critical("More than half of videos failed. exiting")
                    raise OSError("Too much videos failed to download")

            logger.info("retrieve channel-info for all videos (author details)")
            get_videos_authors_info(succeeded)

            logger.info("download all author's profile pictures")
            self.download_authors_branding()

            logger.info("creating JSON files")
            self.make_json_files(succeeded)
        except KeyboardInterrupt:
            logger.error("KeyboardInterrupt, exiting.")
            return 1
        except Exception as exc:
            logger.error(f"Interrupting process due to error: {exc}")
            logger.exception(exc)
            return 1
        else:
            logger.info("Finishing ZIM file…")
            self.zim_file.finish()
        finally:
            self.report_progress()
            logger.info("removing temp folder")
            shutil.rmtree(self.build_dir, ignore_errors=True)

        logger.info("all done!")

    def add_zimui(self):
        "Fix for zimui dist folder missing or empty when user forgets"
        "to build the UI or if they are using the repo without the UI."
        if not (
            self.zimui_dist.exists()
            and self.zimui_dist.is_dir()
            and any(self.zimui_dist.iterdir())
        ):
            raise ValueError(
                "zimui/dist is empty or missing. Please build the UI first: "
                "cd zimui && corepack enable && yarn install && yarn build."
            )

        logger.info(f"Adding files in {self.zimui_dist}")
        for file in self.zimui_dist.rglob("*"):
            if file.is_dir():
                continue
            path = str(Path(file).relative_to(self.zimui_dist))
            logger.debug(f"Adding {path} to ZIM")
            if path == "index.html":  # Change index.html title and add to ZIM
                index_html_path = self.zimui_dist / path
                html_content = index_html_path.read_text(encoding="utf-8")
                new_html_content = re.sub(
                    r"<title>.*?</title>",
                    f"<title>{self.title}</title>",
                    html_content,
                    flags=re.IGNORECASE,
                )
                self.zim_file.add_item_for(
                    path=path,
                    content=new_html_content,
                    mimetype="text/html",
                    is_front=True,
                )
            else:
                self.zim_file.add_item_for(
                    path,
                    fpath=file,
                    is_front=False,
                )

    def s3_credentials_ok(self):
        logger.info("testing S3 Optimization Cache credentials")
        self.s3_storage = KiwixStorage(self.s3_url_with_credentials)
        if not self.s3_storage.check_credentials(
            list_buckets=True, bucket=True, write=True, read=True, failsafe=True
        ):
            logger.error("S3 cache connection error testing permissions.")
            logger.error(f"  Server: {self.s3_storage.url.netloc}")
            logger.error(f"  Bucket: {self.s3_storage.bucket_name}")
            logger.error(f"  Key ID: {self.s3_storage.params.get('keyid')}")
            logger.error(f"  Public IP: {get_public_ip()}")
            return False
        return True

    def validate_date_range_input(self):
        try:
            self.video_date_range = yt_dlp.utils.DateRange(
                self.dateafter, self.datebefore
            )
        except Exception as exc:
            logger.error(
                "Invalid date range. Valid --dateafter/--datebefore format: "
                "YYYYMMDD or (now|today)[+-][0-9](day|week|month|year)(s)."
            )
            raise ValueError(f"Invalid date range: {exc}") from exc

    def validate_dateafter_input(self):
        """Backward-compatible alias for the former dateafter validator."""
        self.validate_date_range_input()

    def prepare_build_folder(self):
        """prepare build folder before we start downloading data"""

        # cache folder to store youtube-api results
        self.cache_dir.mkdir(exist_ok=True)
        self.subtitles_cache_dir.mkdir(exist_ok=True)
        self.chapters_cache_dir.mkdir(exist_ok=True)

        # make videos placeholder
        self.videos_dir.mkdir(exist_ok=True)

        # make channels placeholder (profile files)
        self.channels_dir.mkdir(exist_ok=True)

    def check_branding_values(self):
        """checks that user-supplied images and colors are valid (so to fail early)

        Images are checked for existence or downloaded then resized
        Colors are check for validity"""

        # skip this step if none of related values were supplied
        if not sum(
            [
                bool(x)
                for x in (
                    self.profile_image,
                    self.banner_image,
                    self.main_color,
                    self.secondary_color,
                )
            ]
        ):
            return
        logger.info("checking your branding files and values")
        if self.profile_image:
            if isinstance(self.profile_image, str) and self.profile_image.startswith(
                "http"
            ):
                stream_file(self.profile_image, self.profile_path)
            else:
                self.profile_image = Path(self.profile_image)
                if not self.profile_image.exists():
                    raise OSError(
                        f"--profile image could not be found: {self.profile_image}"
                    )
                shutil.copy(self.profile_image, self.profile_path)
            resize_image(self.profile_path, width=100, height=100, method="thumbnail")
        if self.banner_image:
            if isinstance(self.banner_image, str) and self.banner_image.startswith(
                "http"
            ):
                stream_file(self.banner_image, self.banner_path)
            else:
                self.banner_image = Path(self.banner_image)
                if not self.banner_image.exists():
                    raise OSError(
                        f"--banner image could not be found: {self.banner_image}"
                    )
                shutil.copy(self.banner_image, self.banner_path)
            resize_image(self.banner_path, width=1060, height=175, method="thumbnail")

        if self.main_color and not is_hex_color(self.main_color):
            raise ValueError(
                f"--main-color is not a valid hex color: {self.main_color}"
            )

        if self.secondary_color and not is_hex_color(self.secondary_color):
            raise ValueError(
                "--secondary_color-color is not "
                f"a valid hex color: {self.secondary_color}"
            )

    def extract_playlists(self):
        """prepare a list of Playlist from user request

        USER: we fetch the hidden channel associate to it
        CHANNEL (and USER): we grab all playlists + `uploads` playlist
        PLAYLIST: we retrieve from the playlist Id(s)"""

        (
            self.playlists,
            self.main_channel_id,
            self.user_long_uploads_playlist_id,
            self.user_short_uploads_playlist_id,
            self.user_lives_playlist_id,
            self.is_playlist,
        ) = extract_playlists_details_from(self.youtube_id)

    def extract_videos_list(self):
        all_videos = load_json(self.cache_dir, "videos")
        if all_videos is None:
            all_videos = {}

            empty_playlists = []
            # we only return video_ids that we'll use later on. per-playlist JSON stored
            for playlist in self.playlists:
                videos_json = get_videos_json(playlist.playlist_id)
                # filter in videos within date range and filter away deleted videos
                skip_outofrange = functools.partial(
                    skip_outofrange_videos, self.video_date_range
                )
                filter_videos = filter(skip_outofrange, videos_json)
                filter_videos = filter(skip_deleted_videos, filter_videos)
                filter_videos = filter(skip_non_public_videos, filter_videos)
                filter_videos = list(filter_videos)
                if len(filter_videos) == 0:
                    logger.warning(
                        f"Playlist '{playlist.playlist_id}' is empty, will be ignored"
                    )
                    empty_playlists.append(playlist)
                all_videos.update(
                    {v["contentDetails"]["videoId"]: v for v in filter_videos}
                )
            save_json(self.cache_dir, "videos", all_videos)

            for playlist in empty_playlists:
                self.playlists.remove(playlist)

            # Raise exception if no videos found in playlists
            if not self.playlists:
                raise Exception("No videos found in playlists")
        self.videos_ids = [*all_videos.keys()]  # unpacking so it's subscriptable

    def get_yt_dlp_options(self):
        """the yt-dlp options shared by every download we do"""

        options = {
            "cachedir": self.videos_dir,
            "writethumbnail": True,
            "write_all_thumbnails": False,
            "writesubtitles": True,
            "allsubtitles": True,
            "subtitlesformat": "vtt",
            "keepvideo": False,
            "ignoreerrors": False,
            "retries": 20,
            "fragment-retries": 50,
            "skip-unavailable-fragments": True,
            # "external_downloader": "aria2c",
            # "external_downloader_args": ["--max-tries=20", "--retry-wait=30"],
            "outtmpl": str(self.videos_dir.joinpath("%(id)s", "video.%(ext)s")),
            "preferredcodec": self.video_format,
            "format": "bestvideo*+bestaudio/best",
            "y2z_videos_dir": self.videos_dir,
        }
        if self.all_subtitles:
            options.update({"writeautomaticsub": True})
        if self.extractor_args:
            options.update({"extractor_args": self.extractor_args})
        return options

    def download_video_files(self, max_concurrency):
        options = self.get_yt_dlp_options()

        # find number of actuall parallel workers
        nb_videos = self.video_ids_count
        concurrency = nb_videos if nb_videos < max_concurrency else max_concurrency

        # short-circuit concurency if we have only one thread (can help debug)
        if concurrency <= 1:
            return self.download_video_files_batch(options, self.videos_ids)

        # prepare out videos_ids batches
        def get_slot():
            n = 0
            while True:
                yield n
                n += 1
                if n >= concurrency:
                    n = 0

        batches = [[] for _ in range(0, concurrency)]
        slot = get_slot()
        for video_id in self.videos_ids:
            batches[next(slot)].append(video_id)

        overall_succeeded = []
        overall_failed = []
        # execute the batches concurrently
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            fs = [
                executor.submit(self.download_video_files_batch, options, videos_ids)
                for videos_ids in batches
            ]
            done, not_done = concurrent.futures.wait(
                fs, return_when=concurrent.futures.ALL_COMPLETED
            )

            # we have some `not_done` batches, indicating errors within
            if not_done:
                logger.critical(
                    "Not all video-processing batches completed. Cancelling…"
                )
                for future in not_done:
                    exc = future.exception()
                    if exc:
                        logger.exception(exc)
                        raise exc

            # retrieve our list of successful/failed video_ids
            for future in done:
                succeeded, failed = future.result()
                overall_succeeded += succeeded
                overall_failed += failed

        # remove left-over files for failed downloads
        logger.debug(f"removing left-over files of {len(overall_failed)} failed videos")
        for video_id in overall_failed:
            shutil.rmtree(self.videos_dir.joinpath(video_id), ignore_errors=True)

        return overall_succeeded, overall_failed

    def download_from_cache(
        self, key, dest_path, encoder_version=None, max_age_seconds=None
    ):
        """whether it successfully downloaded from cache"""
        if not self.s3_storage:
            raise Exception(
                "Cannot download from cache if s3_storage is not configured"
            )

        if encoder_version:
            if self.use_any_optimized_version:
                if not self.s3_storage.has_object(key, self.s3_storage.bucket_name):
                    return False
            elif not self.s3_storage.has_object_matching_meta(
                key, tag="encoder_version", value=f"v{encoder_version}"
            ):
                return False
        elif not self.s3_storage.has_object(key, self.s3_storage.bucket_name):
            return False

        if max_age_seconds is not None:
            try:
                response = self.s3_storage.client.head_object(
                    Bucket=self.s3_storage.bucket_name, Key=key
                )
                age_seconds = (
                    dt.datetime.now(dt.UTC) - response["LastModified"]
                ).total_seconds()
                if age_seconds > max_age_seconds:
                    logger.debug(f"S3 cache for {key} is expired")
                    return False
            except Exception:
                return False

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.s3_storage.download_file(key, dest_path)
        except Exception as exc:
            logger.error(f"{key} failed to download from cache: {exc}")
            return False
        logger.info(f"downloaded {dest_path} from cache at {key}")
        return True

    def upload_to_cache(self, key, dest_path, encoder_version=None):
        """whether it successfully uploaded to cache"""
        if not self.s3_storage:
            raise Exception("Cannot upload to cache if s3_storage is not configured")
        try:
            meta = {"encoder_version": f"v{encoder_version}"} if encoder_version else {}
            self.s3_storage.upload_file(dest_path, key, meta=meta)
        except Exception as exc:
            logger.error(f"{key} failed to upload to cache: {exc}")
            return False
        logger.info(f"uploaded {dest_path} to cache at {key}")
        return True

    def get_video_preset(self):
        """the zimscraperlib preset to re-encode videos with"""

        preset = {
            ("mp4", "low"): VideoMp4Low,
            ("mp4", "high"): VideoMp4High,
            ("webm", "low"): VideoWebmLow,
            ("webm", "medium"): VideoWebmMedium,
            ("webm", "high"): VideoWebmHigh,
        }.get((self.video_format, self.video_quality))
        if not preset:
            raise Exception(
                f"Impossible to find preset for {self.video_format} video format "
                f"({self.video_quality} quality)"
            )
        return preset()

    def download_video(self, video_id, options):
        """download the video from cache/youtube and return True if successful"""

        preset = self.get_video_preset()
        options_copy = options.copy()
        video_location = options_copy["y2z_videos_dir"].joinpath(video_id)
        video_path = video_location.joinpath(f"video.{self.video_format}")
        zim_path = f"videos/{video_id}/video.{self.video_format}"

        s3_key = None
        if self.s3_storage:
            s3_key = f"{self.video_format}/{self.video_quality}/{video_id}"
            logger.debug(
                f"Attempting to download video file for {video_id} from cache..."
            )
            if self.download_from_cache(s3_key, video_path, preset.VERSION):
                self.add_file_to_zim(
                    zim_path,
                    video_path,
                    callback=Callback(delete_callback, args=(video_path,)),
                )
                self.videos_zim_path.update({video_id: zim_path})
                return True

        try:
            # skip downloading the thumbnails
            options_copy.update(
                {
                    "writethumbnail": False,
                    "writesubtitles": False,
                    "allsubtitles": False,
                    "writeautomaticsub": False,
                }
            )
            with yt_dlp.YoutubeDL(options_copy) as ydl:
                ydl.download([video_id])

            if self.skip_reencoding:
                video_path = find_video_in_dir(video_location, video_id)
                zim_path = f"videos/{video_id}/video{video_path.suffix}"
            else:
                post_process_video(
                    video_location,
                    video_id,
                    preset,
                    self.video_format,
                )

            self.add_file_to_zim(
                zim_path,
                video_path,
                callback=Callback(delete_callback, args=(video_path,)),
            )
            self.videos_zim_path.update({video_id: zim_path})
        except (
            yt_dlp.utils.DownloadError,
            FileNotFoundError,
            subprocess.CalledProcessError,
        ) as exc:
            logger.error(f"Video file for {video_id} could not be downloaded")
            logger.debug(exc)
            return False
        else:  # upload to cache only if everything went well
            if self.s3_storage:
                logger.debug(f"Uploading video file for {video_id} to cache ...")
                self.upload_to_cache(s3_key, video_path, preset.VERSION)
            return True

    def download_thumbnail(self, video_id, options):
        """download the thumbnail from cache/youtube and return True if successful"""

        preset = WebpHigh()
        options_copy = options.copy()
        video_location = options_copy["y2z_videos_dir"].joinpath(video_id)
        thumbnail_path = video_location.joinpath("video.webp")
        zim_path = f"videos/{video_id}/video.webp"

        s3_key = None
        if self.s3_storage:
            s3_key = f"thumbnails/high/{video_id}"
            logger.debug(
                f"Attempting to download thumbnail for {video_id} from cache..."
            )
            if self.download_from_cache(s3_key, thumbnail_path, preset.VERSION):
                self.add_file_to_zim(
                    zim_path,
                    thumbnail_path,
                    callback=Callback(delete_callback, args=(thumbnail_path,)),
                )
                return True

        try:
            # skip downloading the video
            options_copy.update(
                {
                    "skip_download": True,
                    "writesubtitles": False,
                    "allsubtitles": False,
                    "writeautomaticsub": False,
                }
            )
            with yt_dlp.YoutubeDL(options_copy) as ydl:
                ydl.download([video_id])
            process_thumbnail(thumbnail_path, preset.options)
            self.add_file_to_zim(
                zim_path,
                thumbnail_path,
                callback=Callback(delete_callback, args=(thumbnail_path,)),
            )
        except (
            yt_dlp.utils.DownloadError,
            FileNotFoundError,
            subprocess.CalledProcessError,
        ) as exc:
            logger.error(f"Thumbnail for {video_id} could not be downloaded")
            logger.debug(exc)
            return False
        else:  # upload to cache only if everything went well
            if self.s3_storage:
                logger.debug(f"Uploading thumbnail for {video_id} to cache ...")
                self.upload_to_cache(s3_key, thumbnail_path, preset.VERSION)
            return True

    def add_chapters_to_zim(self, video_id: str):
        """add chapters file to zim file"""

        chapters_file = self.videos_dir.joinpath(video_id, "chapters.vtt")
        if chapters_file.exists():
            self.add_file_to_zim(
                f"videos/{video_id}/{chapters_file.name}",
                chapters_file,
                callback=Callback(delete_callback, args=(chapters_file,)),
            )

    def _write_chapters_vtt(self, video_id, chapters):
        """write chapters list to a .vtt file in videos_dir and return path"""
        chapters_file = self.videos_dir.joinpath(video_id, "chapters.vtt")
        chapters_file.parent.mkdir(parents=True, exist_ok=True)

        with chapters_file.open("w", encoding="utf8") as chapter_f:
            chapter_f.write("WEBVTT\n\n")
            for chapter in chapters:
                start = chapter["start_time"]
                end = chapter["end_time"]
                title = chapter["title"]
                start_time = (
                    f"{int(start // 3600):02}:"
                    f"{int((start % 3600) // 60):02}:"
                    f"{int(start % 60):02}."
                    f"{int((start % 1) * 1000):03}"
                )
                end_time = (
                    f"{int(end // 3600):02}:"
                    f"{int((end % 3600) // 60):02}:"
                    f"{int(end % 60):02}."
                    f"{int((end % 1) * 1000):03}"
                )
                chapter_f.write(f"{start_time} --> {end_time}\n")
                chapter_f.write(f"{title}\n\n")
        return chapters_file

    def generate_chapters_vtt(self, video_id):
        """generate the chapters file of a video if chapters available"""

        s3_chapters_key = f"chapters/{video_id}.json"
        chapters_path = self.chapters_cache_dir.joinpath(f"{video_id}.json")

        if self.s3_storage:
            if self.download_from_cache(
                s3_chapters_key,
                chapters_path,
                max_age_seconds=self.subtitles_chapters_cache_expiry_seconds,
            ):
                logger.info(f"chapters for {video_id} loaded from S3 cache")
                with open(chapters_path, encoding="utf-8") as f:
                    cached = json.load(f)
                chapters = cached.get("chapters", [])
                if chapters:
                    self._write_chapters_vtt(video_id, chapters)
                    self.add_chapters_to_zim(video_id)
                return

        metadata_file = self.videos_dir.joinpath(video_id, "video.info.json")
        if metadata_file.exists():
            with open(metadata_file, encoding="utf-8") as f:
                metadata = json.load(f)
                chapters = metadata.get("chapters", [])

                if not chapters:
                    logger.info(f"No chapters found for {video_id}")
                    return

                logger.info(f"Found {len(chapters)} chapters for {video_id}")

                save_json(
                    self.chapters_cache_dir,
                    video_id,
                    {"chapters": chapters},
                )

                self._write_chapters_vtt(video_id, chapters)
                logger.info(f"Chapters file saved for {video_id}")
                self.add_chapters_to_zim(video_id)

                if self.s3_storage:
                    self.upload_to_cache(s3_chapters_key, chapters_path)

    def fetch_video_subtitles_list(self, video_id: str) -> Subtitles:
        """fetch list of subtitles for a video"""

        video_dir = self.videos_dir.joinpath(video_id)
        languages = [
            x.stem.split(".")[1]
            for x in video_dir.iterdir()
            if x.is_file() and x.name.endswith(".vtt") and x.name != "chapters.vtt"
        ]

        def to_subtitle_object(lang: str) -> Subtitle:
            try:
                try:
                    subtitle = get_language(YOUTUBE_LANG_MAP.get(lang, lang))
                except NotFoundError:
                    lang_simpl = re.sub(r"^([a-z]{2})-.+$", r"\1", lang)
                    subtitle = get_language(
                        YOUTUBE_LANG_MAP.get(lang_simpl, lang_simpl)
                    )
            except Exception:
                logger.error(f"Failed to get language details for {lang}")
                raise
            if not subtitle:
                logger.error(f"Empty language details retrieved for {lang}")
                raise Exception("Empty language details")
            return Subtitle(
                code=lang,
                name=f"{subtitle.english} - {subtitle.query}",
            )

        # Youtube.com sorts subtitles by English name
        return Subtitles(
            subtitles=sorted(map(to_subtitle_object, languages), key=lambda x: x.name)
        )

    def add_video_subtitles_to_zim(self, video_id: str):
        """add subtitles files to zim file"""

        for file in self.videos_dir.joinpath(video_id).iterdir():
            if file.suffix == ".vtt":
                self.add_file_to_zim(
                    f"videos/{video_id}/{file.name}",
                    file,
                    callback=Callback(delete_callback, args=(file,)),
                )

    def download_subtitles(self, video_id, options):
        """download subtitles for a video"""

        s3_subtitles_key = f"subtitles/{video_id}.json"
        subtitles_path = self.subtitles_cache_dir.joinpath(f"{video_id}.json")

        if self.s3_storage:
            if self.download_from_cache(
                s3_subtitles_key,
                subtitles_path,
                max_age_seconds=self.subtitles_chapters_cache_expiry_seconds,
            ):
                logger.info(f"subtitles for {video_id} loaded from S3 cache")
                # retrieve language codes from cached JSON
                # to know which .vtt files to fetch
                with open(subtitles_path, encoding="utf-8") as f:
                    cached = json.load(f)

                video_dir = self.videos_dir.joinpath(video_id)
                video_dir.mkdir(parents=True, exist_ok=True)

                for subtitle in cached.get("subtitles", []):
                    lang = subtitle["code"]
                    vtt_filename = f"video.{lang}.vtt"
                    vtt_s3_key = f"subtitles/{video_id}/{vtt_filename}"
                    vtt_path = video_dir / vtt_filename

                    if not self.download_from_cache(
                        vtt_s3_key,
                        vtt_path,
                        max_age_seconds=self.subtitles_chapters_cache_expiry_seconds,
                    ):
                        # if any .vtt is missing
                        # fall through to yt_dlp for the whole video
                        logger.warning(
                            f"subtitle {vtt_filename} for {video_id} "
                            "missing from cache, re-downloading from yt_dlp"
                        )
                        break
                else:
                    # all .vtt files retrieved succeffuly
                    self.add_video_subtitles_to_zim(video_id)
                    return

        options_copy = options.copy()
        options_copy.update(
            {"skip_download": True, "writethumbnail": False, "writeinfojson": True}
        )
        try:
            with yt_dlp.YoutubeDL(options_copy) as ydl:
                ydl.download([video_id])
            subtitles_list = self.fetch_video_subtitles_list(video_id)
            # save subtitles to cache for generating JSON files later
            save_json(
                self.subtitles_cache_dir,
                video_id,
                subtitles_list.model_dump(by_alias=True),
            )
            self.add_video_subtitles_to_zim(video_id)
        except Exception:
            logger.error(f"Could not download subtitles for {video_id}")
            return

        # upload JSON and each .vtt to s3
        if self.s3_storage:
            self.upload_to_cache(s3_subtitles_key, subtitles_path)
            video_dir = self.videos_dir.joinpath(video_id)

            for vtt_file in video_dir.iterdir():
                if vtt_file.suffix == ".vtt" and vtt_file.name != "chapters.vtt":
                    self.upload_to_cache(
                        f"subtitles/{video_id}/{vtt_file.name}", vtt_file
                    )

    def download_video_files_batch(self, options, videos_ids):
        """download video file and thumbnail for all videos in batch

        returning succeeded and failed video ids"""

        succeeded = []
        failed = []
        for video_id in videos_ids:
            run_pending()
            if self.download_video(video_id, options) and self.download_thumbnail(
                video_id, options
            ):
                self.download_subtitles(video_id, options)
                self.generate_chapters_vtt(video_id)
                succeeded.append(video_id)
            else:
                failed.append(video_id)
            self.videos_processed += 1
        return succeeded, failed

    def download_authors_branding(self):
        videos_channels_json = load_mandatory_json(self.cache_dir, "videos_channels")
        uniq_channel_ids = list(
            {chan["channelId"] for chan in videos_channels_json.values()}
        )
        for channel_id in uniq_channel_ids:
            save_channel_branding(self.channels_dir, channel_id, save_banner=False)
            channel_profile_path = self.channels_dir / channel_id / "profile.jpg"
            self.add_file_to_zim(
                f"channels/{channel_id}/profile.jpg",
                channel_profile_path,
                callback=Callback(delete_callback, args=(channel_profile_path,)),
            )

    def add_main_channel_branding_to_zim(self):
        """add main channel branding to zim file"""
        branding_items = [
            ("profile.jpg", self.profile_path),
            ("banner.jpg", self.banner_path),
            ("favicon.png", self.build_dir / "favicon.png"),
        ]
        for filename, path in branding_items:
            if path.exists():
                self.add_file_to_zim(
                    filename, path, callback=Callback(delete_callback, args=(path,))
                )

    def update_metadata(self):
        # we use title, description, profile and banner of channel/user
        # or channel of first playlist
        if not self.main_channel_id:
            raise Exception("main_channel_id is mandatory")
        try:
            main_channel_json = get_channel_json(self.main_channel_id)
        except KeyError:
            main_channel_json = {"snippet": {"title": "Unknown", "description": ""}}
        else:
            save_channel_branding(
                self.channels_dir, self.main_channel_id, save_banner=True
            )

        # if a single playlist was requested, use if for names;
        # otherwise, use main_channel's details.
        auto_title = (
            self.playlists[0].title
            if self.is_playlist and len(self.playlists) == 1
            else main_channel_json["snippet"]["title"].strip()
        )
        auto_description = (
            clean_text(self.playlists[0].description)
            if self.is_playlist and len(self.playlists) == 1
            else clean_text(main_channel_json["snippet"]["description"])
        ) or "-"
        self.title = self.title or auto_title or "-"
        self.description, self.long_description = compute_descriptions(
            default_description=auto_description,
            user_description=self.description,
            user_long_description=self.long_description,
        )

        if self.creator is None:
            if self.is_single_channel:
                self.creator = _("Youtube Channel “{title}”").format(
                    title=main_channel_json["snippet"]["title"]
                )
            else:
                self.creator = _("Youtube Channels")

        self.tags = self.tags or ["youtube"]
        if "_videos:yes" not in self.tags:
            self.tags.append("_videos:yes")

        # copy our main_channel branding into /(profile|banner).jpg if not supplied
        if not self.profile_path.exists():
            shutil.copy(
                self.channels_dir.joinpath(self.main_channel_id, "profile.jpg"),
                self.profile_path,
            )
        channel_banner_path = self.channels_dir.joinpath(
            self.main_channel_id, "banner.jpg"
        )
        if not self.banner_path.exists() and channel_banner_path.exists():
            shutil.copy(channel_banner_path, self.banner_path)
            resize_image(self.banner_path, width=1060, height=175, method="thumbnail")

        # set colors from images if not supplied
        if self.main_color is None or self.secondary_color is None:
            profile_main, profile_secondary = get_colors(self.profile_path)
            self.main_color = self.main_color or profile_main
            self.secondary_color = self.secondary_color or profile_secondary

        # convert profile image to png for favicon
        png_profile_path = self.build_dir.joinpath("profile.png")
        convert_image(self.profile_path, png_profile_path)

        resize_image(
            png_profile_path,
            width=48,
            height=48,
            method="thumbnail",
            dst=self.build_dir.joinpath("favicon.png"),
        )
        png_profile_path.unlink()

    def make_json_files(self, actual_videos_ids):
        """Generate JSON files to be consumed by the frontend"""

        def remove_unused_videos():
            for path in self.videos_dir.iterdir():
                if path.is_dir() and path.name not in actual_videos_ids:
                    logger.debug(f"Removing unused video {path.name}")
                    shutil.rmtree(path, ignore_errors=True)

        def is_present(video):
            """whether this video has actually been succeffuly downloaded"""
            return video["contentDetails"]["videoId"] in actual_videos_ids

        def video_has_channel(videos_channels, video):
            return video["contentDetails"]["videoId"] in videos_channels

        def get_thumbnail_path(video_id):
            return f"videos/{video_id}/video.webp"

        subtitles_by_video: dict[str, list[Subtitle]] = {}

        def get_subtitles(video_id) -> list[Subtitle]:
            if video_id not in subtitles_by_video:
                subtitles_list = load_json(self.subtitles_cache_dir, video_id)
                subtitles_by_video[video_id] = [
                    Subtitle(**subtitle)
                    for subtitle in (
                        [] if subtitles_list is None else subtitles_list["subtitles"]
                    )
                ]
            return subtitles_by_video[video_id]

        audio_languages_by_video: dict[str, AudioLanguage | None] = {}

        def get_audio_language(video_id) -> AudioLanguage | None:
            if video_id not in audio_languages_by_video:
                code = videos_channels.get(video_id, {}).get("defaultAudioLanguage")
                audio_languages_by_video[video_id] = (
                    AudioLanguage(code=code, name=language_name(code)) if code else None
                )
            return audio_languages_by_video[video_id]

        def get_audio_language_code(video_id) -> str | None:
            audio_language = get_audio_language(video_id)
            return audio_language.code if audio_language else None

        def get_chapters(video_id) -> list[Chapter]:
            chapters_list = load_json(self.chapters_cache_dir, video_id)
            if chapters_list is None:
                return []
            return chapters_list["chapters"]

        def get_videos_list(playlist):
            videos = load_mandatory_json(
                self.cache_dir, f"playlist_{playlist.playlist_id}_videos"
            )
            videos = list(filter(skip_deleted_videos, videos))
            videos = list(filter(is_present, videos))
            videos = list(filter(has_channel, videos))
            videos = sorted(videos, key=lambda v: v["snippet"]["position"])
            return videos

        def generate_video_object(video) -> Video:
            video_id = video["contentDetails"]["videoId"]
            author = videos_channels[video_id]
            subtitles_list = get_subtitles(video_id)
            channel_data = get_channel_json(author["channelId"])
            chapters_list = get_chapters(video_id)

            return Video(
                id=video_id,
                title=video["snippet"]["title"],
                description=video["snippet"]["description"],
                author=Author(
                    channel_id=author["channelId"],
                    channel_title=author["channelTitle"],
                    channel_description=channel_data["snippet"]["description"],
                    channel_joined_date=channel_data["snippet"]["publishedAt"],
                    profile_path=f"channels/{author['channelId']}/profile.jpg",
                    banner_path=f"channels/{author['channelId']}/banner.jpg",
                ),
                publication_date=video["contentDetails"]["videoPublishedAt"],
                video_path=self.videos_zim_path[video_id],
                thumbnail_path=get_thumbnail_path(video_id),
                subtitle_path=f"videos/{video_id}" if len(subtitles_list) > 0 else None,
                subtitle_list=subtitles_list,
                audio_language=get_audio_language(video_id),
                chapters_path=(
                    f"videos/{video_id}" if len(chapters_list) > 0 else None
                ),
                chapter_list=chapters_list,
                duration=videos_channels[video_id]["duration"],
            )

        def generate_video_preview_object(video) -> VideoPreview:
            video_id = video["contentDetails"]["videoId"]
            return VideoPreview(
                slug=get_video_slug(video),
                id=video_id,
                title=video["snippet"]["title"],
                thumbnail_path=get_thumbnail_path(video_id),
                duration=videos_channels[video_id]["duration"],
                audio_language=get_audio_language(video_id),
                subtitle_list=get_subtitles(video_id),
            )

        def get_video_slug(video) -> str:
            title = video["snippet"]["title"]
            video_id = video["contentDetails"]["videoId"]
            return f"{get_slug(title)}-{video_id[:4]}"

        def generate_playlist_object(playlist) -> Playlist:
            channel_data = get_channel_json(playlist.creator_id)
            videos = get_videos_list(playlist)
            playlist_videos = [generate_video_preview_object(video) for video in videos]
            playlist_duration = 0
            # add videos to ZIM index
            for video in videos:
                video_id = video["contentDetails"]["videoId"]
                playlist_duration += videos_channels[video_id]["duration_seconds"]
            for idx, video_obj in enumerate(playlist_videos):
                self.add_custom_item_to_zim_index(
                    video_obj.title,
                    videos[idx]["snippet"]["description"],
                    video_obj.slug,
                    f"watch/{video_obj.slug}?list={get_playlist_slug(playlist)}",
                )

            return Playlist(
                id=playlist.playlist_id,
                slug=get_playlist_slug(playlist),
                title=playlist.title,
                description=playlist.description,
                videos=playlist_videos,
                publication_date=playlist.published_at,
                author=Author(
                    channel_id=playlist.creator_id,
                    channel_title=playlist.creator_name,
                    channel_description=channel_data["snippet"]["description"],
                    channel_joined_date=channel_data["snippet"]["publishedAt"],
                    profile_path=f"channels/{playlist.creator_id}/profile.jpg",
                    banner_path=f"channels/{playlist.creator_id}/banner.jpg",
                ),
                videos_count=len(videos),
                thumbnail_path=get_thumbnail_path(
                    videos[0]["contentDetails"]["videoId"]
                ),
                duration=isodate.duration_isoformat(
                    dt.timedelta(seconds=playlist_duration)
                ),
            )

        def generate_playlist_preview_object(playlist) -> PlaylistPreview:
            videos = get_videos_list(playlist)
            playlist_duration = 0
            language_groups: dict[
                tuple[str | None, tuple[str, ...]], list[PlaylistVideo]
            ] = {}
            for video in videos:
                video_id = video["contentDetails"]["videoId"]
                playlist_duration += videos_channels[video_id]["duration_seconds"]
                key = (
                    get_audio_language_code(video_id),
                    tuple(subtitle.code for subtitle in get_subtitles(video_id)),
                )
                language_groups.setdefault(key, []).append(
                    PlaylistVideo(
                        slug=get_video_slug(video),
                        duration=videos_channels[video_id]["duration"],
                    )
                )
            return PlaylistPreview(
                slug=get_playlist_slug(playlist),
                id=playlist.playlist_id,
                title=playlist.title,
                thumbnail_path=get_thumbnail_path(
                    videos[0]["contentDetails"]["videoId"]
                ),
                videos_count=len(videos),
                main_video_slug=get_video_slug(videos[0]),
                duration=isodate.duration_isoformat(
                    dt.timedelta(seconds=playlist_duration)
                ),
                language_groups=[
                    PlaylistLanguageGroup(
                        audio_language=audio_language,
                        subtitle_languages=list(subtitle_languages),
                        videos=group_videos,
                    )
                    for (
                        audio_language,
                        subtitle_languages,
                    ), group_videos in language_groups.items()
                ],
            )

        def get_playlist_slug(playlist) -> str:
            return f"{get_slug(playlist.title)}-{playlist.playlist_id[-4:]}"

        videos = load_mandatory_json(self.cache_dir, "videos").values()
        # filter videos so we only include the ones we could retrieve
        videos = list(filter(is_present, videos))
        videos_channels = load_mandatory_json(self.cache_dir, "videos_channels")
        has_channel = functools.partial(video_has_channel, videos_channels)
        # filter videos to exclude those for which we have no channel (#76)
        videos = list(filter(has_channel, videos))
        audio_languages_catalog: dict[str, AudioLanguage] = {}
        subtitle_languages_catalog: dict[str, Subtitle] = {}
        for video in videos:
            slug = get_video_slug(video)
            video_obj = generate_video_object(video)
            if video_obj.audio_language:
                audio_languages_catalog.setdefault(
                    video_obj.audio_language.code, video_obj.audio_language
                )
            for subtitle in video_obj.subtitle_list:
                subtitle_languages_catalog.setdefault(subtitle.code, subtitle)
            self.zim_file.add_item_for(
                path=f"videos/{slug}.json",
                title=slug,
                content=video_obj.model_dump_json(by_alias=True, indent=2),
                mimetype="application/json",
                is_front=False,
            )

        # write playlists JSON files
        playlist_list: list[PlaylistPreview] = []
        home_playlist_list: list[Playlist] = []

        user_long_uploads_playlist_slug = None
        user_short_uploads_playlist_slug = None
        user_lives_playlist_slug = None

        empty_playlists = list(
            filter(lambda playlist: len(get_videos_list(playlist)) == 0, self.playlists)
        )
        for empty_playlist in empty_playlists:
            logger.warning(
                f"Removing finally empty playlist {empty_playlist.playlist_id}"
            )
            self.playlists.remove(empty_playlist)

        if len(self.playlists) == 0:
            raise Exception("No playlist succeeded to download")

        for playlist in self.playlists:
            playlist_slug = get_playlist_slug(playlist)
            playlist_path = f"playlists/{playlist_slug}.json"

            playlist_obj = generate_playlist_object(playlist)
            self.zim_file.add_item_for(
                path=playlist_path,
                title=playlist.title,
                content=playlist_obj.model_dump_json(by_alias=True, indent=2),
                mimetype="application/json",
                is_front=False,
            )

            # add playlist to ZIM index
            self.add_custom_item_to_zim_index(
                playlist_obj.title,
                playlist_obj.description,
                playlist_slug,
                f"playlist/{playlist_slug}",
            )

            # modify playlist object for preview on homepage
            playlist_obj.videos = playlist_obj.videos[:12]

            home_playlist_list.append(playlist_obj)
            if playlist.playlist_id == self.user_long_uploads_playlist_id:
                user_long_uploads_playlist_slug = playlist_slug
            elif playlist.playlist_id == self.user_short_uploads_playlist_id:
                user_short_uploads_playlist_slug = playlist_slug
            elif playlist.playlist_id == self.user_lives_playlist_id:
                user_lives_playlist_slug = playlist_slug
            else:
                playlist_list.append(generate_playlist_preview_object(playlist))

        # write playlists.json file
        self.zim_file.add_item_for(
            path="playlists.json",
            title="Playlists",
            content=Playlists(playlists=playlist_list).model_dump_json(
                by_alias=True, indent=2
            ),
            mimetype="application/json",
            is_front=False,
        )

        # write home_playlists.json file
        self.zim_file.add_item_for(
            path="home_playlists.json",
            title="Home Playlists",
            content=HomePlaylists(playlists=home_playlist_list).model_dump_json(
                by_alias=True, indent=2
            ),
            mimetype="application/json",
            is_front=False,
        )

        # write channel.json file
        channel_data = get_channel_json(self.main_channel_id)
        self.zim_file.add_item_for(
            path="channel.json",
            title=self.title,
            content=Channel(
                id=str(self.main_channel_id),
                title=str(self.title),
                description=str(self.description),
                channel_name=channel_data["snippet"]["title"],
                channel_description=channel_data["snippet"]["description"],
                profile_path="profile.jpg",
                banner_path="banner.jpg",
                first_playlist=home_playlist_list[0].slug,
                user_long_uploads_playlist=user_long_uploads_playlist_slug,
                user_short_uploads_playlist=user_short_uploads_playlist_slug,
                user_lives_playlist=user_lives_playlist_slug,
                playlist_count=len(self.playlists),
                joined_date=channel_data["snippet"]["publishedAt"],
                audio_languages=sorted(
                    audio_languages_catalog.values(), key=lambda item: item.name
                ),
                subtitle_languages=sorted(
                    subtitle_languages_catalog.values(), key=lambda item: item.name
                ),
            ).model_dump_json(by_alias=True, indent=2),
            mimetype="application/json",
            is_front=False,
        )

        # write config.json file
        self.zim_file.add_item_for(
            path="config.json",
            title="Config",
            content=Config(
                main_color=self.main_color, secondary_color=self.secondary_color
            ).model_dump_json(by_alias=True, indent=2),
            mimetype="application/json",
            is_front=False,
        )

        # clean videos left out in videos directory
        remove_unused_videos()

    def add_file_to_zim(
        self,
        path: str,
        fpath: Path,
        callback: Callback | list[Callback] | None = None,
    ):
        """add a file to a ZIM file"""

        if not fpath.exists():
            logger.error(f"File {fpath} does not exist")
            return
        logger.debug(f"Adding {path} to ZIM")
        self.zim_file.add_item_for(
            path,
            fpath=fpath,
            callbacks=callback,
        )

    def add_custom_item_to_zim_index(
        self, title: str, content: str, fname: str, zimui_redirect: str
    ):
        """add a custom item to the ZIM index"""

        redirect_url = f"../index.html#/{zimui_redirect}"
        html_content = (
            f"<html><head><title>{title}</title>"
            f'<meta http-equiv="refresh" content="0;URL=\'{redirect_url}\'" />'
            f"</head><body></body></html>"
        )

        logger.debug(f"Adding {fname} to ZIM index")
        self.zim_file.add_item_for(
            title=title,
            path="index/" + fname,
            content=bytes(html_content, "utf-8"),
            mimetype="text/html",
            index_data=IndexData(title=title, content=content),
        )

    def report_progress(self):
        """report progress to stats file"""

        if not self.stats_path:
            return
        progress = {
            "done": self.videos_processed,
            "total": self.video_ids_count,
        }
        self.stats_path.write_text(json.dumps(progress, indent=2))
