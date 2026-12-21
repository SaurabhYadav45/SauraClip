import json
from pathlib import Path

import httpx
from fastapi import HTTPException
from PIL import Image
from starlette.requests import Request

from app.main import app, capabilities, health
from app.models import ExtractMode, MediaType, Platform
from app.services import extract_service, image_service, media_service
from app.services.extract_service import (
    _format_provider_error,
    build_x_share_url,
    extract_text_from_video,
)
from app.services.media_service import (
    _MetaTagParser,
    _build_presets,
    _extract_tiktok_slideshow_images,
    _extract_ydl_image_urls,
    _pick_best_video,
)
from app.services.rate_limiter import SlidingWindowRateLimiter
from app.services.url_validator import looks_like_short_form, validate_and_detect_platform


def _fake_request(ip: str = "203.0.113.10") -> Request:
    scope = {
        "type": "http",
        "method": "GET",
        "path": "/",
        "headers": [(b"x-forwarded-for", ip.encode("ascii"))],
        "client": (ip, 12345),
    }
    return Request(scope)


def test_health_and_capabilities():
    assert health() == {"status": "ok", "service": "SauraClip API"}

    caps = capabilities()
    assert caps.yt_dlp_ready is True
    assert caps.ffmpeg_ready is True
    assert set(caps.supported_platforms) == {
        Platform.YOUTUBE,
        Platform.INSTAGRAM,
        Platform.TIKTOK,
        Platform.FACEBOOK,
        Platform.TWITTER,
    }


    assert set(caps.engines.keys()) == {"deepseek", "openai", "captions"}


def test_validate_supported_platforms():
    assert validate_and_detect_platform("https://youtube.com/shorts/abc123")[1] == Platform.YOUTUBE
    assert validate_and_detect_platform("youtu.be/abc123")[1] == Platform.YOUTUBE
    assert (
        validate_and_detect_platform("https://www.instagram.com/reel/Cxyz123/")[1]
        == Platform.INSTAGRAM
    )
    assert (
        validate_and_detect_platform("https://www.tiktok.com/@creator/video/7123456789012345678")[1]
        == Platform.TIKTOK
    )
    assert validate_and_detect_platform("https://vm.tiktok.com/ZM123abc/")[1] == Platform.TIKTOK
    assert validate_and_detect_platform("https://vt.tiktok.com/ZS123abc/")[1] == Platform.TIKTOK
    assert validate_and_detect_platform("https://fb.watch/xyz/")[1] == Platform.FACEBOOK
    assert validate_and_detect_platform("https://x.com/user/status/12345")[1] == Platform.TWITTER


def test_reject_private_or_unsupported_urls():
    for bad in ("http://localhost:8000/video", "https://example.com/video.mp4", ""):
        try:
            validate_and_detect_platform(bad)
            assert False, f"Expected ValueError for {bad}"
        except ValueError:
            pass


def test_short_form_detection_and_x_share_url():
    assert looks_like_short_form("https://youtube.com/shorts/abc") is True
    assert looks_like_short_form("https://instagram.com/reel/xyz") is True
    assert looks_like_short_form("https://www.tiktok.com/@creator/video/123", 180.0) is True
    assert looks_like_short_form("https://vm.tiktok.com/ZM123/") is True
    assert looks_like_short_form("https://youtube.com/watch?v=1", 45.0) is True
    assert looks_like_short_form("https://youtube.com/watch?v=1", 600.0) is False

    share_url = build_x_share_url("Waqt sab kuch sikha deta hai.")
    assert share_url.startswith("https://x.com/intent/tweet?text=")
    assert "Waqt" in share_url


def test_rate_limiter_enforces_limit():
    limiter = SlidingWindowRateLimiter(max_requests_per_minute=2)
    req = _fake_request()
    limiter.check(req)
    limiter.check(req)
    try:
        limiter.check(req)
        assert False, "Expected HTTPException 429"
    except HTTPException as exc:
        assert exc.status_code == 429


def test_build_presets_vertical_youtube_short_matches_true_tiers_and_combined_size():
    short_info = {
        "duration": 80.0,
        "formats": [
            {"format_id": "140", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.2", "protocol": "https", "abr": 129, "filesize": 1288212},
            {"format_id": "251", "ext": "webm", "vcodec": "none", "acodec": "opus", "protocol": "https", "abr": 160, "filesize": 1064760},
            {"format_id": "133", "ext": "mp4", "width": 240, "height": 426, "vcodec": "avc1.4D4015", "acodec": "none", "protocol": "https", "tbr": 120, "filesize": 1198605},
            {"format_id": "134", "ext": "mp4", "width": 360, "height": 640, "vcodec": "avc1.4D401E", "acodec": "none", "protocol": "https", "tbr": 278, "filesize": 2770636},
            {"format_id": "396", "ext": "mp4", "width": 360, "height": 640, "vcodec": "av01.0.01M.08", "acodec": "none", "protocol": "https", "tbr": 283, "filesize": 2817916},
            {"format_id": "135", "ext": "mp4", "width": 480, "height": 854, "vcodec": "avc1.4D401F", "acodec": "none", "protocol": "https", "tbr": 489, "filesize": 4865090},
            {"format_id": "780", "ext": "webm", "width": 608, "height": 1080, "vcodec": "vp9", "acodec": "none", "protocol": "https", "tbr": 860, "filesize": 8554248},
            {"format_id": "136", "ext": "mp4", "width": 720, "height": 1280, "vcodec": "avc1.4D401F", "acodec": "none", "protocol": "https", "tbr": 1060, "filesize": 10540854},
            {"format_id": "137", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "avc1.640028", "acodec": "none", "protocol": "https", "tbr": 2757, "filesize": 27398342},
            {"format_id": "616", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "vp09.00.40.08", "acodec": "none", "protocol": "m3u8_native", "tbr": 5512, "filesize": None},
        ],
    }
    presets, duration_s = _build_presets(short_info, has_ffmpeg=True)
    by_id = {p.format_id: p for p in presets}

    assert duration_s == 80.0

    assert list(by_id.keys()) == ["best", "720", "480", "360", "240", "mp3", "m4a"]
    assert by_id["best"].resolution == "1080p"
    assert by_id["best"].filesize_mb == 27.39
    assert by_id["720"].filesize_mb == 11.32
    assert by_id["480"].filesize_mb == 5.9
    assert by_id["360"].filesize_mb == 3.91
    assert by_id["240"].filesize_mb == 2.41
    assert by_id["mp3"].filesize_mb == 1.83
    assert by_id["m4a"].filesize_mb == 1.23

    # Non-HLS avc1 format must beat m3u8_native vp09 and 608x1080
    assert _pick_best_video(short_info["formats"], 1080, has_ffmpeg=True)["format_id"] == "137"
    assert _pick_best_video(short_info["formats"], 720, has_ffmpeg=True)["format_id"] == "136"


def test_build_presets_progressive_format_does_not_double_count_audio():
    insta_info = {
        "duration": 30.0,
        "formats": [
            {"format_id": "mp4-540", "ext": "mp4", "width": 540, "height": 960, "vcodec": "avc1", "acodec": "mp4a", "protocol": "https", "filesize": 5242880},
            {"format_id": "aud-1", "ext": "m4a", "vcodec": "none", "acodec": "mp4a", "protocol": "https", "filesize": 1048576},
        ],
    }
    presets, duration_s = _build_presets(insta_info, has_ffmpeg=True)
    by_id = {p.format_id: p for p in presets}

    assert duration_s == 30.0
    assert by_id["best"].resolution == "540p"
    assert by_id["best"].filesize_mb == 5.0
    assert by_id["m4a"].filesize_mb == 1.0


def test_build_presets_instagram_540p_and_inferred_duration():
    reel_info = {
        "duration": None,
        "formats": [
            {"format_id": "aud", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.5", "protocol": "https", "tbr": 60.939, "filesize": 423037},
            {"format_id": "v360", "ext": "mp4", "width": 360, "height": 640, "vcodec": "vp09", "acodec": "none", "protocol": "https", "tbr": 178.259, "filesize": 1233701},
            {"format_id": "v540", "ext": "mp4", "width": 540, "height": 960, "vcodec": "vp09", "acodec": "none", "protocol": "https", "tbr": 513.726, "filesize": 3555414},
            {"format_id": "v720", "ext": "mp4", "width": 720, "height": 1280, "vcodec": "vp09", "acodec": "none", "protocol": "https", "tbr": 1005.875, "filesize": 6961497},
            {"format_id": "v1080", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "vp09", "acodec": "none", "protocol": "https", "tbr": 1464.911, "filesize": 10138408},
        ],
    }
    presets, duration_s = _build_presets(reel_info, has_ffmpeg=True)
    by_id = {p.format_id: p for p in presets}

    assert duration_s == 55.4
    assert list(by_id.keys()) == ["best", "720", "540", "360", "mp3", "m4a"]
    assert by_id["best"].resolution == "1080p"
    assert by_id["best"].filesize_mb == 10.1
    assert by_id["720"].filesize_mb == 7.07
    assert by_id["540"].filesize_mb == 3.82
    assert by_id["360"].filesize_mb == 1.61
    assert by_id["mp3"].filesize_mb == 1.27
    assert by_id["m4a"].filesize_mb == 0.4


def test_build_presets_twitter_progressive_none_codecs_beat_hls():
    x_info = {
        "duration": 96.48,
        "formats": [
            {"format_id": "hls-audio-128000-Audio", "ext": "mp4", "vcodec": "none", "acodec": None, "protocol": "m3u8_native", "tbr": 128},
            {"format_id": "http-632", "ext": "mp4", "width": 320, "height": 568, "vcodec": None, "acodec": None, "protocol": "https", "tbr": 632, "filesize": 2980439},
            {"format_id": "hls-245", "ext": "mp4", "width": 320, "height": 568, "vcodec": "avc1.4d401e", "acodec": "none", "protocol": "m3u8_native", "tbr": 245.148},
            {"format_id": "http-950", "ext": "mp4", "width": 480, "height": 852, "vcodec": None, "acodec": None, "protocol": "https", "tbr": 950, "filesize": 5858506},
            {"format_id": "hls-484", "ext": "mp4", "width": 480, "height": 852, "vcodec": "avc1.4d401f", "acodec": "none", "protocol": "m3u8_native", "tbr": 484.1},
            {"format_id": "http-2176", "ext": "mp4", "width": 720, "height": 1280, "vcodec": None, "acodec": None, "protocol": "https", "tbr": 2176, "filesize": 11624575},
            {"format_id": "http-10368", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": None, "acodec": None, "protocol": "https", "tbr": 10368, "filesize": 48030907},
        ],
    }
    presets, duration_s = _build_presets(x_info, has_ffmpeg=True)
    by_id = {p.format_id: p for p in presets}

    assert duration_s == 96.48
    assert list(by_id.keys()) == ["best", "720", "480", "320", "mp3"]
    assert by_id["best"].filesize_mb == 45.81
    assert by_id["720"].filesize_mb == 11.09
    assert by_id["480"].filesize_mb == 5.59
    assert by_id["320"].filesize_mb == 2.84
    assert by_id["mp3"].filesize_mb == 2.21
    assert _pick_best_video(x_info["formats"], 360, has_ffmpeg=True)["format_id"] == "http-632"
    assert _pick_best_video(x_info["formats"], 1080, has_ffmpeg=True)["format_id"] == "http-10368"


def test_build_presets_captures_intermediate_fb_resolutions():
    fb_info = {
        "duration": 10.0,
        "formats": [
            {"format_id": "fb-a", "ext": "m4a", "vcodec": "none", "acodec": "mp4a.40.5", "protocol": "https", "filesize": 65000},
            {"format_id": "fb-404", "ext": "mp4", "width": 404, "height": 720, "vcodec": "avc1", "acodec": "none", "protocol": "https", "filesize": 1200000},
            {"format_id": "fb-720", "ext": "mp4", "width": 720, "height": 1280, "vcodec": "avc1", "acodec": "none", "protocol": "https", "filesize": 3820000},
            {"format_id": "fb-1080", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "avc1", "acodec": "none", "protocol": "https", "filesize": 5110000},
        ],
    }
    presets, _ = _build_presets(fb_info, has_ffmpeg=True)
    by_id = {p.format_id: p for p in presets}

    assert list(by_id.keys()) == ["best", "720", "480", "mp3", "m4a"]
    assert by_id["480"].resolution == "404p"
    assert by_id["m4a"].filesize_mb == 0.06


def test_build_presets_tiktok_prefers_non_watermarked_h264_and_skips_bytevc2():
    tiktok_info = {
        "duration": 24.0,
        "formats": [
            {"format_id": "audio", "ext": "mp3", "vcodec": "none", "acodec": "mp3", "protocol": "https", "filesize": 384000},
            {"format_id": "bytevc2_1080", "ext": "mp4", "width": 1080, "height": 1920, "vcodec": "bytevc2", "acodec": "aac", "format_note": "UNPLAYABLE", "protocol": "https", "filesize": 4500000},
            {"format_id": "h265_720", "ext": "mp4", "width": 720, "height": 1280, "vcodec": "h265", "acodec": "aac", "protocol": "https", "tbr": 900, "filesize": 2700000},
            {"format_id": "h264_720", "ext": "mp4", "width": 720, "height": 1280, "vcodec": "h264", "acodec": "aac", "format_note": "Direct video", "protocol": "https", "tbr": 850, "filesize": 3200000},
            {"format_id": "download", "ext": "mp4", "width": 720, "height": 1280, "vcodec": "h264", "acodec": "aac", "format_note": "Download video, watermarked", "protocol": "https", "tbr": 1500, "filesize": 5000000},
            {"format_id": "h264_480", "ext": "mp4", "width": 480, "height": 854, "vcodec": "h264", "acodec": "aac", "protocol": "https", "tbr": 600, "filesize": 1800000},
        ],
    }
    presets, duration_s = _build_presets(tiktok_info, has_ffmpeg=True)
    by_id = {p.format_id: p for p in presets}

    assert duration_s == 24.0
    assert list(by_id.keys()) == ["best", "480", "mp3"]
    assert by_id["best"].resolution == "720p"
    # Non-watermarked h264_720 (3.05 MB) must beat watermarked download (4.77 MB) and unplayable bytevc2_1080
    assert by_id["best"].filesize_mb == 3.05
    assert _pick_best_video(tiktok_info["formats"], None, has_ffmpeg=True)["format_id"] == "h264_720"
    assert _pick_best_video(tiktok_info["formats"], 720, has_ffmpeg=True)["format_id"] == "h264_720"


def test_extract_image_urls_from_carousel_html_and_tiktok_slideshow():
    carousel_info = {
        "entries": [
            {
                "thumbnails": [
                    {"url": "https://cdn.example.com/slide1_sm.jpg", "width": 320, "height": 320},
                    {"url": "https://cdn.example.com/slide1_hd.jpg", "width": 1080, "height": 1350},
                ]
            },
            {
                "thumbnails": [
                    {"url": "https://cdn.example.com/slide2_hd.jpg", "width": 1080, "height": 1350},
                ]
            },
        ]
    }
    assert _extract_ydl_image_urls(carousel_info) == [
        "https://cdn.example.com/slide1_hd.jpg",
        "https://cdn.example.com/slide2_hd.jpg",
    ]

    html = """
    <html><head>
      <meta property="og:title" content="Poetry Post" />
      <meta property="og:image" content="https://cdn.example.com/post.jpg" />
      <meta property="og:description" content="Sample caption" />
    </head></html>
    """
    parser = _MetaTagParser()
    parser.feed(html)
    assert parser.title == "Poetry Post"
    assert parser.images == ["https://cdn.example.com/post.jpg"]
    assert parser.description == "Sample caption"

    universal = json.dumps(
        {
            "__DEFAULT_SCOPE__": {
                "webapp.video-detail": {
                    "itemInfo": {
                        "itemStruct": {
                            "imagePost": {
                                "images": [
                                    {"imageURL": {"urlList": ["https://p16.tiktokcdn.com/slide1.jpeg"]}},
                                    {"imageURL": {"urlList": ["https://p16.tiktokcdn.com/slide2.jpeg"]}},
                                ]
                            }
                        }
                    }
                }
            }
        }
    )
    assert _extract_tiktok_slideshow_images(universal) == [
        "https://p16.tiktokcdn.com/slide1.jpeg",
        "https://p16.tiktokcdn.com/slide2.jpeg",
    ]


def _run_coro(coro):
    try:
        while True:
            coro.send(None)
    except StopIteration as stop:
        return stop.value


def test_extract_text_from_image_only_post(tmp_path: Path, monkeypatch):
    img_path = tmp_path / "post.jpg"
    Image.new("RGB", (400, 400), color=(255, 255, 255)).save(img_path, format="JPEG")

    def fake_download_for_extraction(raw_url: str, work_dir: Path, max_duration: int):
        copied = work_dir / "post.jpg"
        copied.write_bytes(img_path.read_bytes())
        return Platform.INSTAGRAM, {"title": "Quote Post"}, None, [copied], []

    async def fake_openai_visual(frames, language):
        assert len(frames) == 1
        return "Waqt sab kuch sikha deta hai.", "Hindi"

    monkeypatch.setattr(extract_service, "download_for_extraction", fake_download_for_extraction)
    monkeypatch.setattr(
        extract_service,
        "detect_engines",
        lambda: {
            "deepseek": False,
            "openai": True,
            "captions": True,
        },
    )
    monkeypatch.setattr(extract_service, "_openai_extract_visual", fake_openai_visual)

    res = _run_coro(
        extract_text_from_video("https://www.instagram.com/p/Cxyz123/", mode=ExtractMode.AUTO)
    )
    assert res.platform == Platform.INSTAGRAM
    assert res.extraction_method == "Post Image Text (Visual OCR)"
    assert res.frames_analyzed == 1
    assert res.text == "Waqt sab kuch sikha deta hai."
    assert res.warnings == []

    audio_res = _run_coro(
        extract_text_from_video("https://www.instagram.com/p/Cxyz123/", mode=ExtractMode.AUDIO)
    )
    assert any("images only" in w for w in audio_res.warnings)


def test_visual_ocr_falls_back_to_deepseek_when_chatgpt_fails(tmp_path: Path, monkeypatch):
    img_path = tmp_path / "post.jpg"
    Image.new("RGB", (400, 400), color=(255, 255, 255)).save(img_path, format="JPEG")

    def fake_download_for_extraction(raw_url: str, work_dir: Path, max_duration: int):
        copied = work_dir / "post.jpg"
        copied.write_bytes(img_path.read_bytes())
        return Platform.TWITTER, {"title": "X Image Post"}, None, [copied], []

    async def fail_openai(frames, language):
        raise RuntimeError("quota exceeded")

    async def ok_deepseek(frames, language):
        return "Consistency beats intensity.", "English"

    monkeypatch.setattr(extract_service, "download_for_extraction", fake_download_for_extraction)
    monkeypatch.setattr(
        extract_service,
        "detect_engines",
        lambda: {
            "deepseek": True,
            "openai": True,
            "captions": True,
        },
    )
    monkeypatch.setattr(extract_service, "_openai_extract_visual", fail_openai)
    monkeypatch.setattr(extract_service, "_deepseek_extract_visual", ok_deepseek)

    res = _run_coro(
        extract_text_from_video("https://x.com/user/status/12345", mode=ExtractMode.VISUAL)
    )
    assert res.text == "Consistency beats intensity."
    assert res.engine == "DeepSeek Vision (deepseek-flash)"
    assert len(res.warnings) == 1
    assert "ChatGPT (gpt-6.1-terra) failed (quota exceeded)" in res.warnings[0]
    assert "DeepSeek (deepseek-flash) worked and completed the task." in res.warnings[0]


def test_provider_error_redacts_secrets():
    fake_secret = "sk-TESTSECRETKEY1234567890"
    req_with_query = httpx.Request(
        "POST",
        f"https://api.example.com/v1/chat/completions?key={fake_secret}",
    )
    resp_503 = httpx.Response(
        503,
        request=req_with_query,
        json={"error": {"message": f"upstream error for Bearer {fake_secret}"}},
    )
    err = httpx.HTTPStatusError("Server error", request=req_with_query, response=resp_503)
    sanitized = _format_provider_error(err)
    assert fake_secret not in sanitized
    assert "key=" not in sanitized
    assert sanitized.startswith("HTTP 503")
    assert fake_secret not in _format_provider_error(
        RuntimeError(f"failed with ?key={fake_secret} and Bearer {fake_secret}")
    )


def test_dual_mode_passes_visual_hint_and_refines_speech(tmp_path: Path, monkeypatch):
    video_path = tmp_path / "clip.mp4"
    video_path.write_bytes(b"fake-mp4")
    frame_path = tmp_path / "frame_001.jpg"
    Image.new("RGB", (64, 64), color=(10, 10, 10)).save(frame_path, format="JPEG")
    audio_path = tmp_path / "audio.mp3"
    audio_path.write_bytes(b"fake-mp3")

    def fake_download_for_extraction(raw_url: str, work_dir: Path, max_duration: int):
        vp = work_dir / "clip.mp4"
        vp.write_bytes(b"fake-mp4")
        return Platform.INSTAGRAM, {"title": "Osho Reel", "duration": 54.0}, vp, [], []

    monkeypatch.setattr(extract_service, "download_for_extraction", fake_download_for_extraction)
    monkeypatch.setattr(
        extract_service,
        "_extract_keyframes",
        lambda vp, out_dir, duration_hint=None: [frame_path],
    )
    monkeypatch.setattr(extract_service, "_extract_audio_mp3", lambda vp, out_dir: audio_path)
    monkeypatch.setattr(
        extract_service,
        "detect_engines",
        lambda: {"deepseek": True, "openai": True, "captions": True},
    )

    async def ok_openai_visual(frames, language):
        return "सभी इंसान मूर्ख हैं पर क्यों?\nओशो ने सभी इंसानों को मूर्ख कहा", "Hindi"

    seen_hints: list[str] = []

    async def ok_openai_audio(ap, language, hint_text=""):
        seen_hints.append(hint_text)
        return "उजाले सभी इंसानों को मूर्ख कहा, लेकिन क्यों?", "Hindi"

    async def ok_filter_audio(audio_text, visual_text, title, language, engines):
        assert "ओशो ने" in visual_text
        assert "लेकिन क्यों?" in audio_text
        return True, "ओशो ने सभी इंसानों को मूर्ख कहा, लेकिन क्यों?", "Hindi", ""

    monkeypatch.setattr(extract_service, "_openai_extract_visual", ok_openai_visual)
    monkeypatch.setattr(extract_service, "_openai_transcribe_audio", ok_openai_audio)
    monkeypatch.setattr(extract_service, "_filter_and_refine_audio_speech", ok_filter_audio)

    res = _run_coro(
        extract_text_from_video("https://www.instagram.com/reel/Cxyz123/", mode=ExtractMode.AUTO)
    )
    assert seen_hints == ["सभी इंसान मूर्ख हैं पर क्यों?\nओशो ने सभी इंसानों को मूर्ख कहा"]
    assert res.visual_text == "सभी इंसान मूर्ख हैं पर क्यों?\nओशो ने सभी इंसानों को मूर्ख कहा"
    assert res.audio_text == "ओशो ने सभी इंसानों को मूर्ख कहा, लेकिन क्यों?"
    assert res.audio_note is None
    assert res.engine == "OpenAI Vision (gpt-6.1-terra) + OpenAI (gpt-transcribe)"
    assert res.warnings == []


def test_dual_mode_excludes_background_songs_and_music(tmp_path: Path, monkeypatch):
    frame_path = tmp_path / "frame_001.jpg"
    Image.new("RGB", (64, 64), color=(10, 10, 10)).save(frame_path, format="JPEG")
    audio_path = tmp_path / "audio.mp3"
    audio_path.write_bytes(b"fake-mp3")

    def fake_download_for_extraction(raw_url: str, work_dir: Path, max_duration: int):
        vp = work_dir / "clip.mp4"
        vp.write_bytes(b"fake-mp4")
        return Platform.INSTAGRAM, {"title": "Shayari Reel", "duration": 18.0}, vp, [], []

    monkeypatch.setattr(extract_service, "download_for_extraction", fake_download_for_extraction)
    monkeypatch.setattr(
        extract_service,
        "_extract_keyframes",
        lambda vp, out_dir, duration_hint=None: [frame_path],
    )
    monkeypatch.setattr(extract_service, "_extract_audio_mp3", lambda vp, out_dir: audio_path)
    monkeypatch.setattr(
        extract_service,
        "detect_engines",
        lambda: {"deepseek": True, "openai": True, "captions": True},
    )

    quote_text = "गोल रोटी बनाते लड़के\nउतने ही सुंदर हैं\nजितनी हवाई जहाज उड़ाती लड़कियाँ।"
    song_lyrics = "तेरे बिना जिया जाए ना, ओ मेरे सनम..."

    async def ok_openai_visual(frames, language):
        return quote_text, "Hindi"

    async def ok_openai_audio(ap, language, hint_text=""):
        return song_lyrics, "Hindi"

    async def reject_song(audio_text, visual_text, title, language, engines):
        return False, "", "", "Background music or song detected — no spoken voice extracted."

    monkeypatch.setattr(extract_service, "_openai_extract_visual", ok_openai_visual)
    monkeypatch.setattr(extract_service, "_openai_transcribe_audio", ok_openai_audio)
    monkeypatch.setattr(extract_service, "_filter_and_refine_audio_speech", reject_song)

    res = _run_coro(
        extract_text_from_video("https://www.instagram.com/reel/Cxyz456/", mode=ExtractMode.AUTO)
    )
    assert res.text == quote_text
    assert res.visual_text == quote_text
    assert res.audio_text is None
    assert res.audio_note == "Background music or song detected — no spoken voice extracted."
    assert res.extraction_method == "On-Screen Text (Quotes / Captions)"
    assert res.engine == "OpenAI Vision (gpt-6.1-terra)"

    # Instrumental hallucination ("Thank you.") is also filtered without needing an LLM call
    is_speech, cleaned, _, note = _run_coro(
        extract_service._filter_and_refine_audio_speech(
            "Thank you.", quote_text, "Shayari Reel", extract_service.OutputLanguage.AUTO, {"openai": False, "deepseek": False}
        )
    )
    assert is_speech is False
    assert cleaned == ""
    assert "background music" in note.lower()


def test_download_for_extraction_decouples_subtitles_from_video(tmp_path: Path, monkeypatch):
    calls: list[dict[str, object]] = []

    class FakeYDL:
        def __init__(self, opts):
            self.opts = opts
            self.format_selector = None

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url: str, download: bool = False):
            calls.append(dict(self.opts, download=download))
            if not download:
                return {
                    "title": "Test YouTube Short",
                    "duration": 60.0,
                    "formats": [
                        {"format_id": "18", "ext": "mp4", "width": 360, "height": 640, "vcodec": "avc1", "acodec": "mp4a", "protocol": "https"}
                    ],
                    "thumbnails": [{"url": "https://i.ytimg.com/vi/abc/maxresdefault.jpg", "width": 1280, "height": 720}],
                }
            if self.opts.get("writesubtitles"):
                raise media_service.yt_dlp.utils.DownloadError("HTTP Error 429: Too Many Requests")
            out_file = Path(str(self.opts["outtmpl"]).replace("%(autonumber)s", "00001").replace("%(ext)s", "mp4"))
            out_file.write_bytes(b"fake-video-data")
            return {"title": "Test YouTube Short"}

    monkeypatch.setattr(media_service.yt_dlp, "YoutubeDL", FakeYDL)
    monkeypatch.setattr(media_service, "get_ffmpeg_path", lambda: "ffmpeg")

    platform, info, video_path, image_paths, sub_paths = media_service.download_for_extraction(
        "https://youtube.com/shorts/un4HKbXU7Yg", tmp_path, 240
    )
    assert platform == Platform.YOUTUBE
    assert video_path is not None and video_path.exists()
    assert image_paths == []
    assert sub_paths == []
    # Video download call must not enable subtitle download
    video_dl_calls = [c for c in calls if c.get("download") and not c.get("skip_download")]
    assert len(video_dl_calls) == 1
    assert not video_dl_calls[0].get("writesubtitles")
    assert not video_dl_calls[0].get("writeautomaticsub")


def test_inspect_video_falls_back_to_image_post_and_carousel(monkeypatch):
    class FailingYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url: str, download: bool = False):
            raise media_service.yt_dlp.utils.DownloadError("There is no video in this post")

    monkeypatch.setattr(media_service.yt_dlp, "YoutubeDL", FailingYDL)
    monkeypatch.setattr(
        media_service,
        "extract_post_images",
        lambda url, platform=None, ydl_info=None, hydrate_sizes=True: image_service.PostImageResult(
            images=[
                image_service.ExtractedImage(
                    url="https://cdn.example.com/photo_1.jpg",
                    ext="jpg",
                    width=1080,
                    height=1350,
                    filesize_bytes=1_572_864,
                )
            ],
            title="Poetry Card",
            author="poet_handle",
            post_id="CxyzPost1",
        ),
    )

    resp = media_service.inspect_video("https://www.instagram.com/p/CxyzPost1/")
    assert resp.media_type == MediaType.IMAGE
    assert resp.title == "Poetry Card"
    assert resp.author == "poet_handle"
    assert resp.formats == []
    assert len(resp.images) == 1
    assert resp.images[0].label == "Original Image"
    assert resp.images[0].filesize_mb == 1.5
    assert resp.thumbnail == "https://cdn.example.com/photo_1.jpg"


def test_inspect_tiktok_slideshow_keeps_audio_and_carousel_without_fake_mp4(monkeypatch):
    class AudioOnlyYDL:
        def __init__(self, opts):
            self.opts = opts

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def extract_info(self, url: str, download: bool = False):
            return {
                "id": "7300000000",
                "title": "TikTok Photo Slideshow",
                "uploader": "creator123",
                "duration": 18.0,
                "formats": [
                    {
                        "format_id": "aud-mp3",
                        "ext": "mp3",
                        "vcodec": "none",
                        "acodec": "mp3",
                        "protocol": "https",
                        "filesize": 432000,
                    }
                ],
            }

    monkeypatch.setattr(media_service.yt_dlp, "YoutubeDL", AudioOnlyYDL)
    monkeypatch.setattr(
        media_service,
        "extract_post_images",
        lambda url, platform=None, ydl_info=None, hydrate_sizes=True: image_service.PostImageResult(
            images=[
                image_service.ExtractedImage(url="https://p16.tiktokcdn.com/s1.webp", ext="webp"),
                image_service.ExtractedImage(url="https://p16.tiktokcdn.com/s2.webp", ext="webp"),
            ],
            title="TikTok Photo Slideshow",
            author="creator123",
            post_id="7300000000",
        ),
    )

    resp = media_service.inspect_video("https://www.tiktok.com/@creator123/photo/7300000000")
    assert resp.media_type == MediaType.CAROUSEL
    assert len(resp.images) == 2
    assert [img.label for img in resp.images] == ["Photo 1", "Photo 2"]
    assert all(fmt.kind == "audio" for fmt in resp.formats)
    assert [fmt.format_id for fmt in resp.formats] == ["mp3"]


def test_instagram_embed_parser_and_gallery_dl_filtering(monkeypatch):
    embed_html = (
        '<html><head><meta property="og:description" content="Carousel caption" /></head><body>'
        '<script>{"shortcode_media":{"edge_sidecar_to_children":{"edges":['
        '{"node":{"is_video":false,"display_url":"https://scontent.cdninstagram.com/slide1.jpg","dimensions":{"width":1080,"height":1350}}},'
        '{"node":{"is_video":true,"display_url":"https://scontent.cdninstagram.com/video_poster.jpg"}},'
        '{"node":{"is_video":false,"display_url":"https://scontent.cdninstagram.com/slide2.jpg","dimensions":{"width":1080,"height":1080}}}'
        ']}}}</script>'
        '<img src="https://scontent.cdninstagram.com/s150x150/avatar.jpg" />'
        "</body></html>"
    )

    class FakeResp:
        def __init__(self, body: bytes):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self, n: int = -1):
            return self.body

    monkeypatch.setattr(
        image_service.urllib.request,
        "urlopen",
        lambda req, timeout=10: FakeResp(embed_html.encode("utf-8")),
    )

    imgs, meta = image_service._fetch_instagram_embed_media("https://www.instagram.com/p/CxyzCarousel/")
    assert [img.url for img in imgs] == [
        "https://scontent.cdninstagram.com/slide1.jpg",
        "https://scontent.cdninstagram.com/slide2.jpg",
    ]
    assert imgs[0].width == 1080 and imgs[0].height == 1350
    assert meta["post_id"] == "CxyzCarousel"
    assert meta["description"] == "Carousel caption"

    class FakeDataJob:
        def __init__(self, url, file=None, resolve=2):
            self.data = [
                (image_service.Message.Directory, "", {"username": "x_author", "content": "Mixed tweet"}),
                (image_service.Message.Url, "https://pbs.twimg.com/media/ABC123?format=jpg&name=small", {"extension": "jpg", "width": 1200, "height": 900}),
                (image_service.Message.Url, "https://video.twimg.com/ext_tw_video/123/vid.mp4", {"extension": "mp4"}),
            ]

        def run(self):
            return 0

    monkeypatch.setattr(image_service.gdl_job, "DataJob", FakeDataJob)
    gdl_imgs, gdl_meta = image_service._extract_with_gallery_dl("https://x.com/x_author/status/999")
    assert len(gdl_imgs) == 1
    assert "name=orig" in gdl_imgs[0].url
    assert gdl_meta["uploader"] == "x_author"


def test_download_image_post_single_zip_and_preview(tmp_path: Path, monkeypatch):
    import io
    import zipfile
    from fastapi.testclient import TestClient

    buf1 = io.BytesIO()
    Image.new("RGB", (300, 300), color=(220, 40, 40)).save(buf1, format="JPEG")
    jpg_bytes = buf1.getvalue()

    buf2 = io.BytesIO()
    Image.new("RGBA", (320, 240), color=(40, 120, 220, 255)).save(buf2, format="PNG")
    png_bytes = buf2.getvalue()

    fake_result = image_service.PostImageResult(
        images=[
            image_service.ExtractedImage(url="https://cdn.example.com/1.jpg", ext="jpg"),
            image_service.ExtractedImage(url="https://cdn.example.com/2.png", ext="png"),
        ],
        title="My Carousel Post",
        author="tester",
    )

    monkeypatch.setattr(
        image_service,
        "extract_post_images",
        lambda *args, **kwargs: fake_result,
    )

    def fake_fetch_bytes(img, extra_headers=None, max_bytes=50 * 1024 * 1024):
        if img.url.endswith("1.jpg"):
            return jpg_bytes, "jpg", "image/jpeg"
        return png_bytes, "png", "image/png"

    monkeypatch.setattr(image_service, "_fetch_verified_image_bytes", fake_fetch_bytes)
    monkeypatch.setattr(image_service, "_IMAGE_PREVIEW_CACHE_DIR", tmp_path / "img_cache")

    tmp_single, path_single, name_single, mime_single = image_service.download_image_post_to_temp(
        "https://www.instagram.com/p/Cabc123/", preset="image", index=1
    )
    try:
        assert path_single.exists()
        assert name_single == "My Carousel Post_02.png"
        assert mime_single == "image/png"
        assert path_single.read_bytes() == png_bytes
    finally:
        tmp_single.cleanup()

    tmp_zip, path_zip, name_zip, mime_zip = image_service.download_image_post_to_temp(
        "https://www.instagram.com/p/Cabc123/", preset="images_zip"
    )
    try:
        assert path_zip.exists()
        assert name_zip == "My Carousel Post-images.zip"
        assert mime_zip == "application/zip"
        with zipfile.ZipFile(path_zip, "r") as zf:
            assert sorted(zf.namelist()) == [
                "My Carousel Post_01.jpg",
                "My Carousel Post_02.png",
            ]
    finally:
        tmp_zip.cleanup()

    preview_path, preview_mime = image_service.get_or_create_image_preview_file(
        "https://www.instagram.com/p/Cabc123/", index=0
    )
    assert preview_path.exists()
    assert preview_mime == "image/jpeg"

    client = TestClient(app)
    res_dl = client.get(
        "/api/download",
        params={"url": "https://www.instagram.com/p/Cabc123/", "preset": "images_zip"},
    )
    assert res_dl.status_code == 200
    assert res_dl.headers["content-type"] == "application/zip"

    res_prev = client.get(
        "/api/preview",
        params={"url": "https://www.instagram.com/p/Cabc123/", "index": 0},
    )
    assert res_prev.status_code == 200
    assert res_prev.headers["content-type"] == "image/jpeg"

    res_bad = client.get(
        "/api/download",
        params={"url": "https://www.instagram.com/p/Cabc123/", "preset": "image", "index": -1},
    )
    assert res_bad.status_code == 422


def test_friendly_media_error_and_story_message(monkeypatch):
    from fastapi.testclient import TestClient

    raw_story_err = (
        "\x1b[0;31mERROR:\x1b[0m [instagram:story] 4056477183178021788: "
        "You need to log in to access this content. Use --cookies-from-browser or --cookies "
        "for the authentication. See https://github.com/yt-dlp/yt-dlp/wiki/FAQ"
    )
    msg = media_service.friendly_media_error(
        media_service.yt_dlp.utils.DownloadError(raw_story_err), context="inspect"
    )
    assert "\x1b" not in msg
    assert "yt-dlp" not in msg
    assert "https://" not in msg
    assert "Instagram Stories require login" in msg

    rate_msg = media_service.friendly_media_error(
        media_service.yt_dlp.utils.DownloadError("HTTP Error 429: Too Many Requests"),
        context="download",
    )
    assert "Too many requests" in rate_msg

    class _NoCookiesSettings:
        ytdlp_cookies_file = ""

    monkeypatch.setattr(media_service, "get_settings", lambda: _NoCookiesSettings())
    client = TestClient(app)
    res_story = client.post(
        "/api/inspect",
        json={"url": "https://www.instagram.com/stories/someuser/4056477183178021788/"},
    )
    assert res_story.status_code == 400
    assert "Instagram Stories require login" in res_story.json()["detail"]
