from types import SimpleNamespace

from youtube2zim.scraper import Youtube2Zim


def _make_scraper(tmp_path, monkeypatch, title):
    zimui_dist = tmp_path / "zimui"
    zimui_dist.mkdir()
    (zimui_dist / "index.html").write_text(
        "<html><head><title>YouTube</title></head><body></body></html>",
        encoding="utf-8",
    )
    scraper = Youtube2Zim(
        youtube_id="UCtest",
        api_key="test-api-key",
        video_format="mp4",
        low_quality=False,
        medium_quality=False,
        nb_videos_per_page=50,
        all_subtitles=False,
        output_dir=tmp_path / "output",
        zimui_dist=zimui_dist,
        fname=None,
        debug=False,
        tmp_dir=tmp_path / "tmp",
        max_concurrency=1,
        language="eng",
        tags="",
        dateafter=None,
        use_any_optimized_version=False,
        s3_url_with_credentials=None,
        publisher="openZIM",
        disable_metadata_checks=True,
        stats_filename=None,
        skip_reencoding=False,
        subtitles_chapters_cache_expiry_days=30,
    )
    scraper.title = title
    items = []
    monkeypatch.setattr(
        scraper,
        "zim_file",
        SimpleNamespace(add_item_for=lambda **kwargs: items.append(kwargs)),
        raising=False,
    )
    return scraper, items


def test_add_zimui_allows_backslashes_and_escapes_html(tmp_path, monkeypatch):
    title = r"Part \1 \g<0> C:\new & </title><script>"
    scraper, items = _make_scraper(tmp_path, monkeypatch, title)

    scraper.add_zimui()

    assert len(items) == 1
    assert items[0]["path"] == "index.html"
    assert items[0]["content"] == (
        "<html><head><title>Part \\1 \\g&lt;0&gt; C:\\new &amp; "
        "&lt;/title&gt;&lt;script&gt;</title></head><body></body></html>"
    )


def test_add_custom_item_to_zim_index_escapes_html_title(tmp_path, monkeypatch):
    title = "Q&A </title><script>"
    scraper, items = _make_scraper(tmp_path, monkeypatch, "Channel")

    scraper.add_custom_item_to_zim_index(title, "Body", "qa-1", "watch/qa-1")

    assert len(items) == 1
    html_text = items[0]["content"].decode("utf-8")
    assert "<title>Q&amp;A &lt;/title&gt;&lt;script&gt;</title>" in html_text
    assert items[0]["title"] == title
    assert items[0]["index_data"].title == title
