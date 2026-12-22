import concurrent.futures
import hashlib
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.request
from io import BytesIO
from pathlib import Path
from typing import Any

import yt_dlp
from PIL import Image

from app.config import get_settings
from app.models import ImageMediaItem, InspectResponse, MediaFormat, MediaType, Platform
from app.services.image_service import (  # noqa: F401
    _IGNORED_IMAGE_TOKENS,
    _MetaTagParser,
    _best_thumbnail_url,
    _extract_tiktok_slideshow_images,
    _extract_ydl_image_urls,
    _fetch_html_post_media,
    _fetch_twitter_post_media,
    _is_usable_image_url,
    download_image_post_to_temp,
    extract_post_images,
    get_or_create_image_preview_file,
)
from app.services.url_validator import looks_like_short_form, validate_and_detect_platform

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9\u0900-\u097F\u0600-\u06FF._ -]+")
_ANSI_ESCAPE_RE = re.compile(r"\x1b\[[0-9;]*m")


def friendly_media_error(exc: Exception, context: str = "inspect") -> str:
    """Convert raw yt-dlp/network exceptions into short, non-technical messages."""
    raw = _ANSI_ESCAPE_RE.sub("", str(exc)).lower()

    if "instagram:story" in raw or "/stories/" in raw:
        return "Instagram Stories require login and aren't supported. Try a public post or Reel link."
    if "not a bot" in raw or ("confirm your age" in raw and "youtube" in raw):
        return "This video requires sign-in verification on YouTube right now. Please try again later."
    if any(tok in raw for tok in ("need to log in", "login required", "use --cookies", "registered users")):
        return "This post requires login to view, so it can't be downloaded."
    if any(tok in raw for tok in ("age-restricted", "age restricted", "inappropriate for some users")):
        return "This post is age-restricted and can't be accessed without login."
    if any(tok in raw for tok in ("private", "unavailable", "does not exist", "been deleted", "removed", "http error 404")):
        return "This post is private, deleted, or unavailable."
    if any(tok in raw for tok in ("429", "too many requests", "rate-limit", "rate limit")):
        return "Too many requests right now. Please wait a moment and try again."
    if any(tok in raw for tok in ("timed out", "timeout", "name or service not known", "getaddrinfo", "connection reset")):
        return "Could not connect to the platform right now. Please try again."
    if any(tok in raw for tok in ("unsupported url", "no video formats", "there is no video")):
        return "No downloadable video or image was found at this link. Make sure the post is public."

    if context == "download":
        return "Could not download this media. Make sure the post is public and try again."
    if context == "preview":
        return "Could not load inline preview. You can still try downloading directly."
    if context == "extract":
        return "Could not access this post for text extraction. Make sure the link is public."
    return "Could not load this post. Make sure the link is public and try again."


def get_ffmpeg_path() -> str | None:
    """Locate ffmpeg from system PATH or bundled imageio-ffmpeg."""
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        return system_ffmpeg
    try:
        import imageio_ffmpeg  # type: ignore

        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and os.path.exists(exe):
            return exe
    except Exception:
        pass
    return None


def sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = _SAFE_FILENAME_RE.sub("", name).strip(" ._")
    if not cleaned:
        cleaned = "sauraclip-media"
    return cleaned[:max_len]


def _base_ydl_opts() -> dict[str, Any]:
    settings = get_settings()
    opts: dict[str, Any] = {
        "quiet": True,
        "no_warnings": True,
        "no_color": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "retries": 2,
        "http_headers": {
            "User-Agent": (
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/131.0.0.0 Safari/537.36"
            )
        },
    }
    ffmpeg_exe = get_ffmpeg_path()
    if ffmpeg_exe:
        opts["ffmpeg_location"] = ffmpeg_exe
    if settings.ytdlp_cookies_file and os.path.exists(settings.ytdlp_cookies_file):
        opts["cookiefile"] = settings.ytdlp_cookies_file
    return opts


_STANDARD_TIERS: tuple[tuple[int, str], ...] = (
    (2160, "2160p 4K"),
    (1440, "1440p 2K"),
    (1080, "1080p Full HD"),
    (720, "720p HD"),
    (540, "540p HD"),
    (480, "480p SD"),
    (360, "360p Compact"),
    (320, "320p Mobile"),
    (240, "240p Lite"),
)

_PREVIEW_CACHE_DIR = Path(tempfile.gettempdir()) / "sauraclip_preview_cache"
_PREVIEW_TTL_SECONDS = 900
_PREVIEW_MAX_FILES = 12
_PREVIEW_LOCK_GUARD = threading.Lock()
_PREVIEW_LOCKS: dict[str, threading.Lock] = {}


def _quality_p(fmt: dict[str, Any]) -> int | None:
    """Return the shorter video dimension (standard quality label for both landscape & vertical)."""
    w = fmt.get("width")
    h = fmt.get("height")
    if isinstance(w, int) and w > 0 and isinstance(h, int) and h > 0:
        return min(w, h)
    if isinstance(h, int) and h > 0:
        return h
    if isinstance(w, int) and w > 0:
        return w
    return None


def _is_hls(fmt: dict[str, Any]) -> bool:
    protocol = str(fmt.get("protocol") or "").lower()
    return "m3u8" in protocol


def _codec_tier(fmt: dict[str, Any]) -> int:
    ext = str(fmt.get("ext") or "").lower()
    vcodec = str(fmt.get("vcodec") or "").lower()
    if ext == "mp4" and (vcodec.startswith("avc1") or vcodec == "h264"):
        return 3
    if ext == "mp4":
        return 2
    if ext == "webm":
        return 1
    return 0


def _estimate_size_bytes(
    fmt: dict[str, Any], duration_seconds: float | None = None
) -> int | None:
    size = fmt.get("filesize") or fmt.get("filesize_approx")
    if isinstance(size, (int, float)) and size > 0:
        return int(size)
    tbr = fmt.get("tbr")
    if (
        isinstance(tbr, (int, float))
        and tbr > 0
        and isinstance(duration_seconds, (int, float))
        and duration_seconds > 0
    ):
        return int((tbr * 1000.0 / 8.0) * duration_seconds)
    return None


def _bytes_to_mb(size_bytes: int | None) -> float | None:
    if isinstance(size_bytes, (int, float)) and size_bytes > 0:
        return max(0.01, round(size_bytes / (1024 * 1024), 2))
    return None


def _is_audio_format(f: dict[str, Any]) -> bool:
    ext = str(f.get("ext") or "").lower()
    if ext == "mhtml":
        return False
    return f.get("vcodec") == "none" and f.get("acodec") != "none"


def _is_video_format(f: dict[str, Any]) -> bool:
    ext = str(f.get("ext") or "").lower()
    if ext in ("mhtml", "m4a", "mp3", "aac", "opus", "ogg", "wav", "flac"):
        return False
    vcodec = str(f.get("vcodec") or "").lower()
    if vcodec in ("none", "bytevc2"):
        return False
    note = str(f.get("format_note") or "").lower()
    if "unplayable" in note:
        return False
    if f.get("vcodec"):
        return True
    has_dims = bool(
        (isinstance(f.get("width"), int) and f["width"] > 0)
        or (isinstance(f.get("height"), int) and f["height"] > 0)
    )
    return has_dims or ext in ("mp4", "webm", "mov", "m4v", "mkv")


def _has_embedded_audio(f: dict[str, Any]) -> bool:
    acodec = f.get("acodec")
    if acodec == "none":
        return False
    if isinstance(acodec, str) and acodec:
        return True
    # Progressive HTTPS MP4s (e.g. Twitter http-*, Instagram 1/2/3) omit acodec but include audio
    return not _is_hls(f)


def _pick_best_audio(
    raw_formats: list[dict[str, Any]], prefer_m4a: bool = True
) -> dict[str, Any] | None:
    audio_candidates = [f for f in raw_formats if _is_audio_format(f)]
    if not audio_candidates:
        return None

    def _rank(f: dict[str, Any]) -> tuple[int, int, int, float, float]:
        ext = str(f.get("ext") or "").lower()
        acodec = str(f.get("acodec") or "").lower()
        fmt_id = str(f.get("format_id") or "").lower()
        is_m4a = 1 if (ext == "m4a" or "mp4a" in acodec) else 0
        return (
            0 if _is_hls(f) else 1,
            is_m4a if prefer_m4a else 0,
            0 if fmt_id.endswith("-drc") else 1,
            float(f.get("abr") or f.get("tbr") or 0),
            float(f.get("filesize") or f.get("filesize_approx") or 0),
        )

    return max(audio_candidates, key=_rank)


def _pick_best_video(
    raw_formats: list[dict[str, Any]],
    target_p: int | None,
    has_ffmpeg: bool,
) -> dict[str, Any] | None:
    video_candidates = [f for f in raw_formats if _is_video_format(f)]
    if not video_candidates:
        return None

    if not has_ffmpeg:
        progressive = [f for f in video_candidates if _has_embedded_audio(f)]
        if progressive:
            video_candidates = progressive

    if target_p is not None:
        bounded = [
            f
            for f in video_candidates
            if (q := _quality_p(f)) is not None and q <= target_p
        ]
        if not bounded:
            return None
        video_candidates = bounded

    def _rank(f: dict[str, Any]) -> tuple[int, int, int, int, int, int, float]:
        q = _quality_p(f) or 0
        note = str(f.get("format_note") or "").lower()
        non_watermarked = 0 if "watermarked" in note else 1
        has_exact_size = 1 if (f.get("filesize") or f.get("filesize_approx")) else 0
        fps = int(f.get("fps") or 0) if isinstance(f.get("fps"), (int, float)) else 0
        tbr = float(f.get("tbr") or 0)
        return (
            non_watermarked,
            q,
            0 if _is_hls(f) else 1,
            has_exact_size,
            _codec_tier(f),
            fps,
            tbr,
        )

    return max(video_candidates, key=_rank)


def _combined_size_mb(
    video_fmt: dict[str, Any] | None,
    audio_fmt: dict[str, Any] | None,
    duration_seconds: float | None,
) -> float | None:
    if not video_fmt:
        return None
    v_bytes = _estimate_size_bytes(video_fmt, duration_seconds)
    if v_bytes is None:
        return None
    if _has_embedded_audio(video_fmt) or not audio_fmt:
        return _bytes_to_mb(v_bytes)
    a_bytes = _estimate_size_bytes(audio_fmt, duration_seconds) or 0
    mux_overhead = int(duration_seconds * 480) if (duration_seconds and duration_seconds > 0) else 0
    return _bytes_to_mb(v_bytes + a_bytes + mux_overhead)


def _probe_http_content_length(
    fmt: dict[str, Any], extra_headers: dict[str, str] | None = None
) -> int | None:
    url = str(fmt.get("url") or "")
    if not url.startswith(("http://", "https://")) or _is_hls(fmt):
        return None
    headers = dict(_base_ydl_opts().get("http_headers") or {})
    if extra_headers:
        headers.update(extra_headers)
    if isinstance(fmt.get("http_headers"), dict):
        for k, v in fmt["http_headers"].items():
            if isinstance(k, str) and isinstance(v, str):
                headers[k] = v
    req = urllib.request.Request(url, method="HEAD", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit():
                val = int(cl)
                if val > 0:
                    return val
    except Exception:
        pass

    # Fallback for CDNs that omit Content-Length on HEAD but support byte-range GET
    range_headers = dict(headers)
    range_headers["Range"] = "bytes=0-0"
    range_req = urllib.request.Request(url, method="GET", headers=range_headers)
    try:
        with urllib.request.urlopen(range_req, timeout=6) as resp:
            cr = resp.headers.get("Content-Range") or ""
            if "/" in cr:
                total = cr.rsplit("/", 1)[-1].strip()
                if total.isdigit():
                    val = int(total)
                    if val > 0:
                        return val
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit() and resp.status == 200:
                val = int(cl)
                return val if val > 0 else None
    except Exception:
        return None
    return None


def _hydrate_missing_sizes(
    formats: list[dict[str, Any]], extra_headers: dict[str, str] | None = None
) -> None:
    """Populate missing filesize on direct HTTPS formats via parallel HTTP HEAD."""
    seen_urls: set[str] = set()
    targets: list[dict[str, Any]] = []
    for fmt in formats:
        if not fmt or fmt.get("filesize"):
            continue
        url = str(fmt.get("url") or "")
        if not url.startswith(("http://", "https://")) or _is_hls(fmt) or url in seen_urls:
            continue
        seen_urls.add(url)
        targets.append(fmt)

    if not targets:
        return

    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(targets))) as pool:
        future_map = {
            pool.submit(_probe_http_content_length, fmt, extra_headers): fmt
            for fmt in targets
        }
        for future in concurrent.futures.as_completed(future_map):
            fmt = future_map[future]
            try:
                size = future.result()
                if size:
                    fmt["filesize"] = size
            except Exception:
                pass


def _infer_duration_seconds(
    formats: list[dict[str, Any]], raw_duration: Any
) -> float | None:
    if isinstance(raw_duration, (int, float)) and raw_duration > 0:
        return float(raw_duration)
    estimates: list[float] = []
    for fmt in formats:
        size = fmt.get("filesize") or fmt.get("filesize_approx")
        tbr = fmt.get("tbr")
        if (
            isinstance(size, (int, float))
            and size > 0
            and isinstance(tbr, (int, float))
            and tbr > 0
        ):
            estimates.append((float(size) * 8.0) / (float(tbr) * 1000.0))
    if estimates:
        estimates.sort()
        return round(estimates[len(estimates) // 2], 1)
    return None


def _build_presets(
    info: dict[str, Any], has_ffmpeg: bool
) -> tuple[list[MediaFormat], float | None]:
    raw_formats: list[dict[str, Any]] = info.get("formats") or []
    best_m4a = _pick_best_audio(raw_formats, prefer_m4a=True)
    best_any_audio = _pick_best_audio(raw_formats, prefer_m4a=False) or best_m4a
    best_video = _pick_best_video(raw_formats, None, has_ffmpeg)
    best_q = _quality_p(best_video) if best_video else None

    tier_matches: list[tuple[int, str, dict[str, Any], int, str]] = []
    matched_targets: set[int] = set()
    emitted_qs: set[int] = set()

    for target_p, label in _STANDARD_TIERS:
        v_fmt = _pick_best_video(raw_formats, target_p, has_ffmpeg)
        if not v_fmt:
            continue
        q = _quality_p(v_fmt)
        if q is None or q < int(target_p * 0.9) or q in emitted_qs:
            continue
        matched_targets.add(target_p)
        emitted_qs.add(q)
        tier_matches.append((target_p, label, v_fmt, q, f"{target_p}p"))

    for target_p, label in _STANDARD_TIERS:
        if target_p in matched_targets:
            continue
        v_fmt = _pick_best_video(raw_formats, target_p, has_ffmpeg)
        if not v_fmt:
            continue
        q = _quality_p(v_fmt)
        if q is None or q < int(target_p * 0.8) or q in emitted_qs:
            continue
        matched_targets.add(target_p)
        emitted_qs.add(q)
        tier_matches.append((target_p, label, v_fmt, q, f"{q}p"))

    tier_matches.sort(key=lambda item: item[0], reverse=True)

    hydrate_candidates: list[dict[str, Any]] = [
        f for f in (best_m4a, best_any_audio, best_video) if f is not None
    ] + [item[2] for item in tier_matches]
    info_headers = (
        {
            k: v
            for k, v in info["http_headers"].items()
            if isinstance(k, str) and isinstance(v, str)
        }
        if isinstance(info.get("http_headers"), dict)
        else None
    )
    _hydrate_missing_sizes(hydrate_candidates, info_headers)

    duration_s = _infer_duration_seconds(hydrate_candidates, info.get("duration"))

    presets: list[MediaFormat] = []
    matched_best_tier = False

    for target_p, label, v_fmt, q, res_label in tier_matches:
        is_top = not presets and best_q is not None and q >= int(best_q * 0.95)
        if is_top:
            matched_best_tier = True
        fps_val = int(v_fmt["fps"]) if isinstance(v_fmt.get("fps"), (int, float)) else None
        presets.append(
            MediaFormat(
                format_id="best" if is_top else str(target_p),
                label=f"{label} MP4" if not is_top else f"{label} MP4 (Best)",
                ext="mp4",
                kind="video",
                resolution=res_label,
                fps=fps_val,
                filesize_mb=_combined_size_mb(v_fmt, best_m4a, duration_s),
                has_audio=True,
            )
        )

    if not matched_best_tier and best_video is not None:
        fps_val = (
            int(best_video["fps"])
            if isinstance(best_video.get("fps"), (int, float))
            else None
        )
        presets.insert(
            0,
            MediaFormat(
                format_id="best",
                label="Best Quality MP4 (Recommended)",
                ext="mp4",
                kind="video",
                resolution=f"{best_q}p" if best_q else "HD",
                fps=fps_val,
                filesize_mb=_combined_size_mb(best_video, best_m4a, duration_s),
                has_audio=True,
            ),
        )

    if best_video is None and best_m4a is None and best_any_audio is None:
        return presets, duration_s

    m4a_bytes = _estimate_size_bytes(best_m4a, duration_s) if best_m4a else None
    if has_ffmpeg:
        mp3_bytes = (
            int((192 * 1000.0 / 8.0) * duration_s)
            if duration_s and duration_s > 0
            else (_estimate_size_bytes(best_any_audio, duration_s) if best_any_audio else None)
        )
        presets.append(
            MediaFormat(
                format_id="mp3",
                label="Audio Only (MP3)",
                ext="mp3",
                kind="audio",
                resolution="192 kbps",
                filesize_mb=_bytes_to_mb(mp3_bytes),
                has_audio=True,
            )
        )
        if best_m4a and (
            str(best_m4a.get("ext") or "").lower() == "m4a"
            or "mp4a" in str(best_m4a.get("acodec") or "").lower()
        ):
            presets.append(
                MediaFormat(
                    format_id="m4a",
                    label="Original Audio (M4A)",
                    ext="m4a",
                    kind="audio",
                    resolution="M4A",
                    filesize_mb=_bytes_to_mb(m4a_bytes),
                    has_audio=True,
                )
            )
    else:
        presets.append(
            MediaFormat(
                format_id="m4a",
                label="Audio Only (M4A)",
                ext="m4a",
                kind="audio",
                resolution="Audio",
                filesize_mb=_bytes_to_mb(m4a_bytes),
                has_audio=True,
            )
        )

    return presets, duration_s


def _make_format_selector(
    ydl: yt_dlp.YoutubeDL, preset: str, has_ffmpeg: bool
):
    def _selector(ctx: dict[str, Any]):
        raw_formats: list[dict[str, Any]] = list(ctx.get("formats") or [])
        if preset in ("mp3", "m4a"):
            audio_fmt = _pick_best_audio(raw_formats, prefer_m4a=(preset == "m4a"))
            fallback = "bestaudio[ext=m4a]/bestaudio/best" if preset == "m4a" else "bestaudio/best"
            spec = str(audio_fmt["format_id"]) if audio_fmt else fallback
            return ydl.build_format_selector(spec)(ctx)

        if preset == "preview":
            video_fmt = None
            for cap in (360, 480, 540, 720, None):
                video_fmt = _pick_best_video(raw_formats, cap, has_ffmpeg)
                if video_fmt:
                    break
        else:
            target_p = None if preset == "best" else int(preset)
            video_fmt = _pick_best_video(raw_formats, target_p, has_ffmpeg)
        if video_fmt:
            v_id = str(video_fmt["format_id"])
            if _has_embedded_audio(video_fmt) or not has_ffmpeg:
                spec = v_id
            else:
                audio_fmt = _pick_best_audio(raw_formats, prefer_m4a=True)
                spec = f"{v_id}+{audio_fmt['format_id']}" if audio_fmt else v_id
        else:
            spec = (
                "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best[ext=mp4]/best"
                if has_ffmpeg
                else "best[ext=mp4][acodec!=none][vcodec!=none]/best[acodec!=none][vcodec!=none]/best"
            )
        return ydl.build_format_selector(spec)(ctx)

    return _selector


def inspect_video(raw_url: str) -> InspectResponse:
    url, platform = validate_and_detect_platform(raw_url)
    settings = get_settings()
    if platform == Platform.INSTAGRAM and "/stories/" in url.lower():
        if not (settings.ytdlp_cookies_file and os.path.exists(settings.ytdlp_cookies_file)):
            raise ValueError(
                "Instagram Stories require login and aren't supported. Try a public post or Reel link."
            )
    opts = _base_ydl_opts()
    opts["skip_download"] = True
    opts["ignore_no_formats_error"] = True

    info: dict[str, Any] = {}
    ydl_error: Exception | None = None
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            extracted = ydl.extract_info(url, download=False)
            if isinstance(extracted, dict):
                info = extracted
    except yt_dlp.utils.DownloadError as exc:
        ydl_error = exc

    raw_entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
    primary_info = raw_entries[0] if raw_entries else info
    has_video = _entry_has_video_format(info) or any(
        _entry_has_video_format(e) for e in raw_entries
    )
    has_ffmpeg = get_ffmpeg_path() is not None

    if not has_video:
        img_result = extract_post_images(
            url,
            platform=platform,
            ydl_info=info or None,
            hydrate_sizes=True,
        )
        if img_result.images:
            audio_presets: list[MediaFormat] = []
            if primary_info.get("formats"):
                built_presets, _ = _build_presets(primary_info, has_ffmpeg)
                audio_presets = [f for f in built_presets if f.kind == "audio"]

            total_images = len(img_result.images)
            image_items = [
                ImageMediaItem(
                    index=idx,
                    url=img.url,
                    label=f"Photo {idx + 1}" if total_images > 1 else "Original Image",
                    ext=img.ext,
                    width=img.width,
                    height=img.height,
                    filesize_mb=_bytes_to_mb(img.filesize_bytes),
                )
                for idx, img in enumerate(img_result.images)
            ]
            fallback_title = (
                img_result.title
                or primary_info.get("title")
                or f"{platform.value.title()} Post"
            )
            fallback_author = (
                img_result.author
                or primary_info.get("uploader")
                or primary_info.get("channel")
                or primary_info.get("uploader_id")
            )
            return InspectResponse(
                platform=platform,
                url=url,
                id=str(img_result.post_id or primary_info.get("id") or "post"),
                title=str(fallback_title),
                author=fallback_author,
                duration_seconds=None,
                thumbnail=image_items[0].url,
                is_short_form=False,
                media_type=MediaType.CAROUSEL if total_images > 1 else MediaType.IMAGE,
                images=image_items,
                formats=audio_presets,
            )

        if ydl_error is not None:
            raise ydl_error
        raise ValueError("Could not retrieve video or image information from this link.")

    formats, duration_s = _build_presets(primary_info, has_ffmpeg)

    return InspectResponse(
        platform=platform,
        url=url,
        id=str(primary_info.get("id") or "video"),
        title=str(primary_info.get("title") or f"{platform.value.title()} Video"),
        author=(
            primary_info.get("uploader")
            or primary_info.get("channel")
            or primary_info.get("uploader_id")
        ),
        duration_seconds=duration_s,
        thumbnail=primary_info.get("thumbnail"),
        is_short_form=looks_like_short_form(url, duration_s),
        media_type=MediaType.VIDEO,
        images=[],
        formats=formats,
    )


def download_media_to_temp(
    raw_url: str, preset: str = "best", index: int = 0
) -> tuple[tempfile.TemporaryDirectory[str], Path, str, str]:
    """Download requested format preset into a temporary directory and return file metadata."""
    if preset in ("image", "images_zip"):
        return download_image_post_to_temp(raw_url, preset=preset, index=index)

    url, platform = validate_and_detect_platform(raw_url)
    ffmpeg_exe = get_ffmpeg_path()
    has_ffmpeg = ffmpeg_exe is not None
    settings = get_settings()

    tmp_dir = tempfile.TemporaryDirectory(prefix="sauraclip_dl_")
    try:
        out_dir = Path(tmp_dir.name)
        opts = _base_ydl_opts()
        opts["outtmpl"] = str(out_dir / "%(title).70s.%(ext)s")
        opts["max_filesize"] = settings.max_download_size_mb * 1024 * 1024

        if preset in ("mp3", "m4a"):
            if has_ffmpeg and preset == "mp3":
                opts["postprocessors"] = [
                    {
                        "key": "FFmpegExtractAudio",
                        "preferredcodec": "mp3",
                        "preferredquality": "192",
                    }
                ]
                mime_type = "audio/mpeg"
            else:
                mime_type = "audio/mp4"
        else:
            if has_ffmpeg:
                opts["merge_output_format"] = "mp4"
            mime_type = "video/mp4"

        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.format_selector = _make_format_selector(ydl, preset, has_ffmpeg)
            info = ydl.extract_info(url, download=True)
            if "entries" in info and info["entries"]:
                info = next((e for e in info["entries"] if e), None) or info

        files = [p for p in out_dir.iterdir() if p.is_file() and not p.name.endswith(".part")]
        if not files:
            raise RuntimeError("Download completed, but no output media file was produced.")

        # Prefer merged mp4/mp3 file if multiple files remain
        files.sort(key=lambda p: p.stat().st_size, reverse=True)
        chosen = files[0]
        title = sanitize_filename(str(info.get("title") or f"{platform.value}-video"))
        download_name = f"{title}{chosen.suffix}"
        if chosen.suffix.lower() == ".mp3":
            mime_type = "audio/mpeg"
        elif chosen.suffix.lower() == ".m4a":
            mime_type = "audio/mp4"
        elif chosen.suffix.lower() == ".webm":
            mime_type = "video/webm"
        return tmp_dir, chosen, download_name, mime_type
    except Exception:
        tmp_dir.cleanup()
        raise


def _download_images(
    image_urls: list[str],
    out_dir: Path,
    extra_headers: dict[str, str] | None = None,
    max_images: int = 8,
) -> list[Path]:
    if not image_urls:
        return []
    out_dir.mkdir(parents=True, exist_ok=True)
    headers = dict(_base_ydl_opts().get("http_headers") or {})
    if extra_headers:
        headers.update(extra_headers)

    saved: list[Path] = []
    seen_hashes: set[str] = set()
    for idx, img_url in enumerate(image_urls):
        if len(saved) >= max_images:
            break
        if not _is_usable_image_url(img_url):
            continue
        req = urllib.request.Request(img_url, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=12) as resp:
                raw_bytes = resp.read(12 * 1024 * 1024)
            digest = hashlib.sha256(raw_bytes).hexdigest()
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
            with Image.open(BytesIO(raw_bytes)) as im:
                if im.width < 120 or im.height < 120:
                    continue
                rgb = im.convert("RGB")
                if max(rgb.width, rgb.height) > 1600:
                    rgb.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                dest = out_dir / f"image_{idx + 1:02d}.jpg"
                rgb.save(dest, format="JPEG", quality=92)
                saved.append(dest)
        except Exception:
            continue
    return saved


def _entry_has_video_format(entry: dict[str, Any]) -> bool:
    return any(_is_video_format(f) for f in (entry.get("formats") or []) if isinstance(f, dict))


def download_for_extraction(
    raw_url: str, work_dir: Path, max_duration: int
) -> tuple[Platform, dict[str, Any], Path | None, list[Path], list[Path]]:
    """
    Download a lightweight video copy (<=720p), post images (for photo/carousel posts),
    plus any available subtitles/captions into work_dir for OCR and transcription.
    Returns (platform, info, video_path, image_paths, sub_paths).
    """
    url, platform = validate_and_detect_platform(raw_url)

    probe_opts = _base_ydl_opts()
    probe_opts["skip_download"] = True
    probe_opts["ignore_no_formats_error"] = True

    info: dict[str, Any] = {}
    ydl_error: Exception | None = None
    try:
        with yt_dlp.YoutubeDL(probe_opts) as ydl:
            extracted = ydl.extract_info(url, download=False)
            if isinstance(extracted, dict):
                info = extracted
    except yt_dlp.utils.DownloadError as exc:
        ydl_error = exc

    raw_entries = [e for e in (info.get("entries") or []) if isinstance(e, dict)]
    primary_info = raw_entries[0] if raw_entries else info

    duration = primary_info.get("duration") or info.get("duration")
    if isinstance(duration, (int, float)) and duration > max_duration:
        raise ValueError(
            f"Video is {int(duration)}s long. Text extraction supports short videos up to {max_duration}s."
        )

    has_video = _entry_has_video_format(info) or any(
        _entry_has_video_format(e) for e in raw_entries
    )
    has_any_format = bool(info.get("formats")) or any(
        bool(e.get("formats")) for e in raw_entries
    )

    video_path: Path | None = None
    sub_paths: list[Path] = []
    dl_info: dict[str, Any] = {}

    if has_video or has_any_format:
        has_ffmpeg = get_ffmpeg_path() is not None
        dl_opts = _base_ydl_opts()
        dl_opts["outtmpl"] = str(work_dir / "source_%(autonumber)s.%(ext)s")
        dl_opts["ignore_no_formats_error"] = True
        if has_ffmpeg:
            dl_opts["merge_output_format"] = "mp4"
        dl_opts["playlist_items"] = "1"

        try:
            with yt_dlp.YoutubeDL(dl_opts) as ydl:
                ydl.format_selector = _make_format_selector(ydl, "720", has_ffmpeg)
                res = ydl.extract_info(url, download=True)
                if isinstance(res, dict):
                    dl_info = res
                    if res.get("entries"):
                        first_dl = next((e for e in res["entries"] if e), None)
                        if isinstance(first_dl, dict):
                            dl_info = first_dl
        except yt_dlp.utils.DownloadError as exc:
            if ydl_error is None:
                ydl_error = exc

        video_exts = {".mp4", ".webm", ".mkv", ".mov", ".m4v"}
        audio_exts = {".mp3", ".m4a", ".aac", ".opus", ".ogg", ".wav"}
        for p in sorted(work_dir.iterdir()):
            if not p.is_file():
                continue
            suffix = p.suffix.lower()
            if suffix in video_exts and video_path is None:
                video_path = p
            elif suffix in audio_exts and video_path is None:
                # Audio-only posts (e.g. TikTok photo slideshows) can still yield audio
                video_path = p

        # Retry once with default yt-dlp format selection if custom 720p selector yielded no file
        if has_video and video_path is None:
            fallback_opts = _base_ydl_opts()
            fallback_opts["outtmpl"] = str(work_dir / "source_fb_%(autonumber)s.%(ext)s")
            if has_ffmpeg:
                fallback_opts["merge_output_format"] = "mp4"
            fallback_opts["playlist_items"] = "1"
            try:
                with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                    res = ydl.extract_info(url, download=True)
                    if isinstance(res, dict):
                        dl_info = res
            except yt_dlp.utils.DownloadError as exc:
                if ydl_error is None:
                    ydl_error = exc

            for p in sorted(work_dir.iterdir()):
                if not p.is_file():
                    continue
                suffix = p.suffix.lower()
                if suffix in video_exts and video_path is None:
                    video_path = p
                elif suffix in audio_exts and video_path is None:
                    video_path = p

        # Fetch subtitles separately (best-effort) so YouTube 429 on captions never aborts video download
        sub_opts = _base_ydl_opts()
        sub_opts["outtmpl"] = str(work_dir / "sub_%(autonumber)s.%(ext)s")
        sub_opts["skip_download"] = True
        sub_opts["writesubtitles"] = True
        sub_opts["writeautomaticsub"] = True
        sub_opts["subtitlesformat"] = "vtt/srt/best"
        sub_opts["ignoreerrors"] = True
        sub_opts["playlist_items"] = "1"
        try:
            with yt_dlp.YoutubeDL(sub_opts) as ydl:
                ydl.extract_info(url, download=True)
        except Exception:
            pass

        sub_exts = {".vtt", ".srt"}
        for p in sorted(work_dir.iterdir()):
            if p.is_file() and p.suffix.lower() in sub_exts:
                sub_paths.append(p)

    merged_info = {**primary_info, **dl_info}
    image_paths: list[Path] = []

    # Fetch images only for photo/carousel posts or audio-only slideshows (never fall back to thumbnail for failed video downloads)
    is_audio_only_file = bool(
        video_path and video_path.suffix.lower() in {".mp3", ".m4a", ".aac", ".opus", ".ogg", ".wav"}
    )
    if (not has_video and video_path is None) or is_audio_only_file or len(raw_entries) > 1:
        img_result = extract_post_images(
            url,
            platform=platform,
            ydl_info=info or None,
            hydrate_sizes=False,
            use_cache=False,
        )
        candidate_urls = [img.url for img in img_result.images]
        if img_result.title:
            merged_info.setdefault("title", img_result.title)
        if img_result.author:
            merged_info.setdefault("uploader", img_result.author)
        if img_result.description:
            merged_info.setdefault("description", img_result.description)

        info_headers = (
            {
                k: v
                for k, v in merged_info["http_headers"].items()
                if isinstance(k, str) and isinstance(v, str)
            }
            if isinstance(merged_info.get("http_headers"), dict)
            else None
        )
        image_paths = _download_images(
            candidate_urls, work_dir / "images", extra_headers=info_headers
        )

    if video_path is None and not image_paths and not str(merged_info.get("description") or "").strip():
        if ydl_error is not None:
            raise ydl_error
        raise ValueError(
            "Could not access media or images from this post. Ensure the link is public."
        )

    return platform, merged_info, video_path, image_paths, sub_paths


def _get_preview_lock(key: str) -> threading.Lock:
    with _PREVIEW_LOCK_GUARD:
        lock = _PREVIEW_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _PREVIEW_LOCKS[key] = lock
        return lock


def _prune_preview_cache() -> None:
    if not _PREVIEW_CACHE_DIR.exists():
        return
    now = time.time()
    files = [p for p in _PREVIEW_CACHE_DIR.iterdir() if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for idx, p in enumerate(files):
        try:
            age = now - p.stat().st_mtime
            if age > _PREVIEW_TTL_SECONDS or idx >= _PREVIEW_MAX_FILES:
                p.unlink(missing_ok=True)
        except OSError:
            pass


def get_or_create_preview_file(raw_url: str) -> tuple[Path, str]:
    """Return a cached lightweight MP4 preview file for inline browser playback."""
    url, _ = validate_and_detect_platform(raw_url)
    key = hashlib.sha256(f"v2:{url}".encode("utf-8")).hexdigest()[:24]
    lock = _get_preview_lock(key)

    with lock:
        _PREVIEW_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for ext in (".mp4", ".webm"):
            candidate = _PREVIEW_CACHE_DIR / f"{key}{ext}"
            if candidate.is_file() and candidate.stat().st_size > 0:
                if now - candidate.stat().st_mtime <= _PREVIEW_TTL_SECONDS:
                    mime = "video/webm" if ext == ".webm" else "video/mp4"
                    return candidate, mime
                candidate.unlink(missing_ok=True)

        _prune_preview_cache()
        tmp_dir, chosen, _, mime_type = download_media_to_temp(url, preset="preview")
        try:
            suffix = chosen.suffix.lower() if chosen.suffix else ".mp4"
            target = _PREVIEW_CACHE_DIR / f"{key}{suffix}"
            shutil.move(str(chosen), str(target))
            return target, mime_type
        finally:
            tmp_dir.cleanup()
