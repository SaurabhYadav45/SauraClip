import concurrent.futures
import hashlib
import html as html_lib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.request
import zipfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlsplit, urlunsplit

import gallery_dl.config as gdl_config
import gallery_dl.job as gdl_job
from gallery_dl.extractor.message import Message
from PIL import Image

from app.config import get_settings
from app.models import Platform
from app.services.url_validator import validate_and_detect_platform

_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

_IGNORED_IMAGE_TOKENS = (
    "favicon",
    "rsrc.php",
    "static.cdninstagram.com",
    "abs.twimg.com",
    "profile_images",
    "default_profile",
    "emoji",
    "sprite",
    ".svg",
)

_VIDEO_OR_AUDIO_EXTS = {
    "mp4",
    "m4v",
    "mov",
    "webm",
    "mkv",
    "m3u8",
    "mpd",
    "mp3",
    "m4a",
    "aac",
    "opus",
    "ogg",
    "wav",
}

_IMAGE_EXT_BY_PIL_FORMAT = {
    "JPEG": ("jpg", "image/jpeg"),
    "MPO": ("jpg", "image/jpeg"),
    "PNG": ("png", "image/png"),
    "WEBP": ("webp", "image/webp"),
    "GIF": ("gif", "image/gif"),
}

_MIME_BY_EXT = {
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "png": "image/png",
    "webp": "image/webp",
    "gif": "image/gif",
}

_SAFE_FILENAME_RE = re.compile(r"[^a-zA-Z0-9\u0900-\u097F\u0600-\u06FF._ -]+")
_IG_SHORTCODE_RE = re.compile(r"/(?:p|reel|tv)/([A-Za-z0-9_-]+)")

_GDL_LOCK = threading.Lock()
_POST_CACHE_LOCK = threading.Lock()
_POST_IMAGE_CACHE: dict[str, tuple[float, "PostImageResult"]] = {}
_POST_CACHE_TTL_SECONDS = 300
_POST_CACHE_MAX_ENTRIES = 64

_IMAGE_PREVIEW_CACHE_DIR = Path(tempfile.gettempdir()) / "sauraclip_image_preview_cache"
_IMAGE_PREVIEW_TTL_SECONDS = 900
_IMAGE_PREVIEW_MAX_FILES = 48
_IMAGE_PREVIEW_LOCKS_GUARD = threading.Lock()
_IMAGE_PREVIEW_LOCKS: dict[str, threading.Lock] = {}


@dataclass
class ExtractedImage:
    url: str
    ext: str = "jpg"
    width: int | None = None
    height: int | None = None
    filesize_bytes: int | None = None
    http_headers: dict[str, str] = field(default_factory=dict)


@dataclass
class PostImageResult:
    images: list[ExtractedImage]
    title: str | None = None
    author: str | None = None
    description: str | None = None
    post_id: str | None = None
    http_headers: dict[str, str] = field(default_factory=dict)


class _MetaTagParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.images: list[str] = []
        self.embed_images: list[str] = []
        self.title: str = ""
        self.description: str = ""
        self.universal_json: str = ""
        self._in_universal_script = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attr_map = {k.lower(): (v or "") for k, v in attrs}
        tag_lower = tag.lower()
        if tag_lower == "meta":
            key = (attr_map.get("property") or attr_map.get("name") or "").lower()
            content = attr_map.get("content", "").strip()
            if not content:
                return
            if key in ("og:image", "og:image:secure_url", "twitter:image", "twitter:image:src"):
                self.images.append(content)
            elif key in ("og:title", "twitter:title") and not self.title:
                self.title = content
            elif key in ("og:description", "twitter:description", "description") and not self.description:
                self.description = content
        elif tag_lower == "img":
            cls = attr_map.get("class", "")
            src = attr_map.get("src", "").strip()
            if src and ("EmbeddedMediaImage" in cls or "ContentImage" in cls):
                self.embed_images.append(html_lib.unescape(src))
        elif tag_lower == "script" and attr_map.get("id") in (
            "__UNIVERSAL_DATA_FOR_REHYDRATION__",
            "SIGI_STATE",
        ):
            self._in_universal_script = True

    def handle_data(self, data: str) -> None:
        if self._in_universal_script:
            self.universal_json += data

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "script" and self._in_universal_script:
            self._in_universal_script = False


def _sanitize_filename(name: str, max_len: int = 80) -> str:
    cleaned = _SAFE_FILENAME_RE.sub("", name).strip(" ._")
    if not cleaned:
        cleaned = "sauraclip-image"
    return cleaned[:max_len]


def _default_headers() -> dict[str, str]:
    return {
        "User-Agent": _USER_AGENT,
        "Accept-Language": "en-US,en;q=0.9",
    }


def _is_usable_image_url(url: str) -> bool:
    if not url or not url.startswith(("http://", "https://")):
        return False
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().strip(".")
    if not host or host in ("localhost", "127.0.0.1", "0.0.0.0"):
        return False
    lower = url.lower()
    if any(tok in lower for tok in _IGNORED_IMAGE_TOKENS):
        return False
    path_ext = Path(parsed.path).suffix.lstrip(".").lower()
    if path_ext in _VIDEO_OR_AUDIO_EXTS:
        return False
    return True


def _infer_ext_from_url(url: str, fallback: str = "jpg") -> str:
    parsed = urlsplit(url)
    ext = Path(parsed.path).suffix.lstrip(".").lower()
    if ext in ("jpg", "jpeg"):
        return "jpg"
    if ext in ("png", "webp", "gif"):
        return ext
    for k, v in parse_qsl(parsed.query, keep_blank_values=True):
        if k.lower() == "format":
            fmt = v.lower()
            if fmt in ("jpg", "jpeg"):
                return "jpg"
            if fmt in ("png", "webp", "gif"):
                return fmt
    return fallback


def _upgrade_twitter_image_url(url: str) -> str:
    parsed = urlsplit(url)
    if (parsed.hostname or "").lower() != "pbs.twimg.com" or "/media/" not in parsed.path:
        return url
    query_items = [(k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True) if k.lower() != "name"]
    query_items.append(("name", "orig"))
    return urlunsplit((parsed.scheme, parsed.netloc, parsed.path, urlencode(query_items), parsed.fragment))


def _dedupe_image_key(url: str) -> str:
    parsed = urlsplit(url)
    # Collapse different Twitter size queries for the same media file
    if (parsed.hostname or "").lower() == "pbs.twimg.com" and "/media/" in parsed.path:
        return f"twimg:{parsed.path}"
    return f"{parsed.netloc}{parsed.path}?{parsed.query}"


def _best_thumbnail_url(entry: dict[str, Any]) -> str | None:
    thumbs = entry.get("thumbnails")
    if isinstance(thumbs, list) and thumbs:
        best_url: str | None = None
        best_score = -1
        for item in thumbs:
            if not isinstance(item, dict):
                continue
            u = str(item.get("url") or "")
            if not _is_usable_image_url(u):
                continue
            w = item.get("width") if isinstance(item.get("width"), int) else 0
            h = item.get("height") if isinstance(item.get("height"), int) else 0
            pref = item.get("preference") if isinstance(item.get("preference"), int) else 0
            score = (w * h) if (w > 0 and h > 0) else (10_000 + pref)
            if score >= best_score:
                best_score = score
                best_url = u
        if best_url:
            return best_url
    thumb = str(entry.get("thumbnail") or "")
    return thumb if _is_usable_image_url(thumb) else None


def _extract_ydl_image_urls(info: dict[str, Any]) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    entries = info.get("entries")
    items = [e for e in entries if isinstance(e, dict)] if isinstance(entries, list) and entries else [info]
    for item in items:
        u = _best_thumbnail_url(item)
        if u and u not in seen:
            seen.add(u)
            urls.append(u)
    return urls


def _extract_tiktok_slideshow_images(universal_json: str) -> list[str]:
    if not universal_json.strip():
        return []
    try:
        data = json.loads(universal_json)
        default_scope = data.get("__DEFAULT_SCOPE__") or {}
        video_detail = default_scope.get("webapp.video-detail") or {}
        item_struct = (video_detail.get("itemInfo") or {}).get("itemStruct") or {}
        image_post = item_struct.get("imagePost") or {}
        images = image_post.get("images") or []
        urls: list[str] = []
        for img_item in images:
            url_list = ((img_item or {}).get("imageURL") or {}).get("urlList") or []
            for candidate in url_list:
                if isinstance(candidate, str) and _is_usable_image_url(candidate):
                    urls.append(candidate)
                    break
        return urls
    except Exception:
        return []


def _fetch_twitter_post_media(url: str) -> tuple[list[ExtractedImage], dict[str, Any]]:
    match = re.search(r"/status/(\d+)", url)
    if not match:
        return [], {}
    tweet_id = match.group(1)
    api_url = f"https://cdn.syndication.twimg.com/tweet-result?id={tweet_id}&lang=en&token=a"
    headers = _default_headers()
    headers["Accept"] = "application/json"
    req = urllib.request.Request(api_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8", errors="ignore"))
    except Exception:
        return [], {}

    images: list[ExtractedImage] = []
    seen: set[str] = set()

    def _add(raw_u: str, w: Any = None, h: Any = None) -> None:
        if not _is_usable_image_url(raw_u):
            return
        upgraded = _upgrade_twitter_image_url(raw_u)
        key = _dedupe_image_key(upgraded)
        if key in seen:
            return
        seen.add(key)
        images.append(
            ExtractedImage(
                url=upgraded,
                ext=_infer_ext_from_url(upgraded, "jpg"),
                width=w if isinstance(w, int) and w > 0 else None,
                height=h if isinstance(h, int) and h > 0 else None,
            )
        )

    for photo in payload.get("photos") or []:
        if isinstance(photo, dict):
            _add(str(photo.get("url") or ""), photo.get("width"), photo.get("height"))

    for media in payload.get("mediaDetails") or []:
        if isinstance(media, dict) and media.get("type") == "photo":
            orig = media.get("original_info") or {}
            _add(
                str(media.get("media_url_https") or ""),
                orig.get("width"),
                orig.get("height"),
            )

    user = payload.get("user") or {}
    author = user.get("name") or user.get("screen_name")
    text = str(payload.get("text") or "").strip()
    meta: dict[str, Any] = {"post_id": tweet_id}
    if text:
        meta["description"] = text
        meta["title"] = text[:80]
    elif author:
        meta["title"] = f"Post by {author}"
    if author:
        meta["uploader"] = author
    return images, meta


def _walk_instagram_media_nodes(node: Any, out: list[ExtractedImage], seen: set[str]) -> None:
    if isinstance(node, list):
        for item in node:
            _walk_instagram_media_nodes(item, out, seen)
        return
    if not isinstance(node, dict):
        return

    # Sidecar carousel container
    sidecar = node.get("edge_sidecar_to_children")
    if isinstance(sidecar, dict) and isinstance(sidecar.get("edges"), list):
        for edge in sidecar["edges"]:
            if isinstance(edge, dict) and isinstance(edge.get("node"), dict):
                _walk_instagram_media_nodes(edge["node"], out, seen)
        return

    carousel_media = node.get("carousel_media")
    if isinstance(carousel_media, list) and carousel_media:
        for item in carousel_media:
            _walk_instagram_media_nodes(item, out, seen)
        return

    is_video = bool(node.get("is_video")) or node.get("media_type") == 2
    if not is_video:
        candidate_url: str | None = None
        width: int | None = None
        height: int | None = None

        resources = node.get("display_resources")
        if isinstance(resources, list) and resources:
            best_res = max(
                (r for r in resources if isinstance(r, dict) and r.get("src")),
                key=lambda r: int(r.get("config_width") or 0) * int(r.get("config_height") or 0),
                default=None,
            )
            if best_res:
                candidate_url = str(best_res["src"])
                width = best_res.get("config_width")
                height = best_res.get("config_height")

        if not candidate_url:
            candidates = (node.get("image_versions2") or {}).get("candidates")
            if isinstance(candidates, list) and candidates:
                best_cand = max(
                    (c for c in candidates if isinstance(c, dict) and c.get("url")),
                    key=lambda c: int(c.get("width") or 0) * int(c.get("height") or 0),
                    default=None,
                )
                if best_cand:
                    candidate_url = str(best_cand["url"])
                    width = best_cand.get("width")
                    height = best_cand.get("height")

        if not candidate_url and isinstance(node.get("display_url"), str):
            candidate_url = node["display_url"]
            dims = node.get("dimensions") or {}
            width = dims.get("width")
            height = dims.get("height")

        if candidate_url and _is_usable_image_url(candidate_url):
            key = _dedupe_image_key(candidate_url)
            if key not in seen:
                seen.add(key)
                out.append(
                    ExtractedImage(
                        url=candidate_url,
                        ext=_infer_ext_from_url(candidate_url, "jpg"),
                        width=width if isinstance(width, int) and width > 0 else None,
                        height=height if isinstance(height, int) and height > 0 else None,
                    )
                )

    for value in node.values():
        if isinstance(value, (dict, list)):
            _walk_instagram_media_nodes(value, out, seen)


def _fetch_instagram_embed_media(url: str) -> tuple[list[ExtractedImage], dict[str, Any]]:
    match = _IG_SHORTCODE_RE.search(urlsplit(url).path)
    if not match:
        return [], {}
    shortcode = match.group(1)
    embed_url = f"https://www.instagram.com/p/{shortcode}/embed/captioned/"
    headers = _default_headers()
    headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    req = urllib.request.Request(embed_url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html_text = resp.read(1_500_000).decode("utf-8", errors="ignore")
    except Exception:
        return [], {}

    images: list[ExtractedImage] = []
    seen: set[str] = set()

    # Check embedded JSON slices inside the Instagram embed HTML
    for json_match in re.finditer(r"(\{\"gql_data\".*?\}|\{\"shortcode_media\".*?\})</script>", html_text):
        try:
            payload = json.loads(json_match.group(1))
            _walk_instagram_media_nodes(payload, images, seen)
        except Exception:
            pass

    if not images:
        # Fallback: extract display_url values directly from inline embed scripts
        for raw_u in re.findall(r'"display_url"\s*:\s*"([^"]+)"', html_text):
            decoded = raw_u.replace("\\/", "/").encode("utf-8").decode("unicode_escape", errors="ignore")
            decoded = html_lib.unescape(decoded)
            if _is_usable_image_url(decoded) and "s150x150" not in decoded:
                key = _dedupe_image_key(decoded)
                if key not in seen:
                    seen.add(key)
                    images.append(ExtractedImage(url=decoded, ext=_infer_ext_from_url(decoded, "jpg")))

    parser = _MetaTagParser()
    try:
        parser.feed(html_text)
    except Exception:
        pass

    if not images:
        for img_u in parser.embed_images + parser.images:
            if _is_usable_image_url(img_u) and "s150x150" not in img_u:
                key = _dedupe_image_key(img_u)
                if key not in seen:
                    seen.add(key)
                    images.append(ExtractedImage(url=img_u, ext=_infer_ext_from_url(img_u, "jpg")))

    meta: dict[str, Any] = {"post_id": shortcode}
    author_match = re.search(r'"username"\s*:\s*"([A-Za-z0-9._]+)"', html_text)
    if author_match:
        meta["uploader"] = author_match.group(1)
    if parser.title:
        meta["title"] = parser.title
    elif author_match:
        meta["title"] = f"Instagram Post by @{author_match.group(1)}"
    if parser.description:
        meta["description"] = parser.description
    return images, meta


def _extract_with_gallery_dl(url: str) -> tuple[list[ExtractedImage], dict[str, Any]]:
    settings = get_settings()
    with _GDL_LOCK:
        gdl_config.set(("extractor",), "timeout", 12)
        gdl_config.set(("extractor",), "retries", 1)
        gdl_config.set(("extractor",), "user-agent", _USER_AGENT)
        if settings.ytdlp_cookies_file and os.path.exists(settings.ytdlp_cookies_file):
            gdl_config.set(("extractor",), "cookies", settings.ytdlp_cookies_file)

    try:
        job = gdl_job.DataJob(url, file=None, resolve=2)
        job.run()
    except Exception:
        return [], {}

    images: list[ExtractedImage] = []
    seen: set[str] = set()
    meta: dict[str, Any] = {}

    for entry in job.data:
        if not isinstance(entry, tuple) or len(entry) < 2:
            continue
        msg_type = entry[0]
        if msg_type == Message.Directory and len(entry) >= 3 and isinstance(entry[2], dict):
            kw = entry[2]
            _populate_gdl_meta(kw, meta)
            continue
        if msg_type != Message.Url or len(entry) < 3:
            continue
        img_url = entry[1]
        kw = entry[2] if isinstance(entry[2], dict) else {}
        _populate_gdl_meta(kw, meta)

        if not isinstance(img_url, str) or not _is_usable_image_url(img_url):
            continue
        ext = str(kw.get("extension") or "").lower().lstrip(".")
        if ext in _VIDEO_OR_AUDIO_EXTS:
            continue
        if not ext:
            ext = _infer_ext_from_url(img_url, "jpg")
        elif ext == "jpeg":
            ext = "jpg"

        upgraded_url = _upgrade_twitter_image_url(img_url)
        key = _dedupe_image_key(upgraded_url)
        if key in seen:
            continue
        seen.add(key)

        w = kw.get("width") if isinstance(kw.get("width"), int) and kw["width"] > 0 else None
        h = kw.get("height") if isinstance(kw.get("height"), int) and kw["height"] > 0 else None
        headers = kw.get("_http_headers") if isinstance(kw.get("_http_headers"), dict) else {}
        clean_headers = {
            k: v for k, v in headers.items() if isinstance(k, str) and isinstance(v, str)
        }
        images.append(
            ExtractedImage(
                url=upgraded_url,
                ext=ext,
                width=w,
                height=h,
                http_headers=clean_headers,
            )
        )

    return images, meta


def _populate_gdl_meta(kw: dict[str, Any], meta: dict[str, Any]) -> None:
    if not meta.get("uploader"):
        for key in ("author", "uploader", "username", "nick"):
            val = kw.get(key)
            if isinstance(val, dict):
                val = val.get("name") or val.get("nick") or val.get("screen_name")
            if isinstance(val, str) and val.strip():
                meta["uploader"] = val.strip()
                break
    if not meta.get("description"):
        for key in ("description", "content", "caption", "title"):
            val = kw.get(key)
            if isinstance(val, str) and val.strip():
                meta["description"] = val.strip()
                break
    if not meta.get("title"):
        desc = meta.get("description") or ""
        if desc:
            meta["title"] = desc.splitlines()[0][:80]
    if not meta.get("post_id"):
        for key in ("post_id", "tweet_id", "shortcode", "id"):
            val = kw.get(key)
            if val is not None and str(val).strip():
                meta["post_id"] = str(val).strip()
                break


def _extract_youtube_community_images(html_text: str) -> list[str]:
    urls: list[str] = []
    seen: set[str] = set()
    for match in re.finditer(r'"backstageImageRenderer"\s*:\s*\{.*?"thumbnails"\s*:\s*(\[[^\]]+\])', html_text):
        try:
            thumbs = json.loads(match.group(1))
            if isinstance(thumbs, list) and thumbs:
                best = max(
                    (t for t in thumbs if isinstance(t, dict) and t.get("url")),
                    key=lambda t: int(t.get("width") or 0) * int(t.get("height") or 0),
                    default=None,
                )
                if best and _is_usable_image_url(str(best["url"])) and best["url"] not in seen:
                    seen.add(best["url"])
                    urls.append(best["url"])
        except Exception:
            continue
    return urls


def _fetch_html_post_media(url: str, platform: Platform) -> tuple[list[str], dict[str, Any]]:
    headers = _default_headers()
    headers["Accept"] = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            html_text = resp.read(1_500_000).decode("utf-8", errors="ignore")
    except Exception:
        return [], {}

    parser = _MetaTagParser()
    try:
        parser.feed(html_text)
    except Exception:
        pass

    urls: list[str] = []
    if platform == Platform.TIKTOK and parser.universal_json:
        urls.extend(_extract_tiktok_slideshow_images(parser.universal_json))
    elif platform == Platform.YOUTUBE:
        urls.extend(_extract_youtube_community_images(html_text))

    for img_url in parser.embed_images + parser.images:
        if _is_usable_image_url(img_url) and img_url not in urls:
            urls.append(img_url)

    meta: dict[str, Any] = {}
    if parser.title:
        meta["title"] = parser.title
    if parser.description:
        meta["description"] = parser.description
    return urls, meta


def _probe_image_size(img: ExtractedImage, extra_headers: dict[str, str] | None = None) -> int | None:
    headers = _default_headers()
    if extra_headers:
        headers.update(extra_headers)
    if img.http_headers:
        headers.update(img.http_headers)
    req = urllib.request.Request(img.url, method="HEAD", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            cl = resp.headers.get("Content-Length")
            if cl and cl.isdigit():
                val = int(cl)
                if val > 0:
                    return val
    except Exception:
        pass
    return None


def _hydrate_image_sizes(
    images: list[ExtractedImage], extra_headers: dict[str, str] | None = None
) -> None:
    targets = [img for img in images if not img.filesize_bytes]
    if not targets:
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(6, len(targets))) as pool:
        future_map = {
            pool.submit(_probe_image_size, img, extra_headers): img for img in targets
        }
        for future in concurrent.futures.as_completed(future_map):
            img = future_map[future]
            try:
                size = future.result()
                if size:
                    img.filesize_bytes = size
            except Exception:
                pass


def _merge_meta(target: dict[str, Any], incoming: dict[str, Any]) -> None:
    for k, v in incoming.items():
        if v is not None and str(v).strip() and not target.get(k):
            target[k] = v


def _cache_get_post_images(url: str) -> PostImageResult | None:
    now = time.time()
    with _POST_CACHE_LOCK:
        entry = _POST_IMAGE_CACHE.get(url)
        if not entry:
            return None
        ts, result = entry
        if now - ts > _POST_CACHE_TTL_SECONDS:
            _POST_IMAGE_CACHE.pop(url, None)
            return None
        return result


def _cache_set_post_images(url: str, result: PostImageResult) -> None:
    now = time.time()
    with _POST_CACHE_LOCK:
        if len(_POST_IMAGE_CACHE) >= _POST_CACHE_MAX_ENTRIES:
            oldest_key = min(_POST_IMAGE_CACHE, key=lambda k: _POST_IMAGE_CACHE[k][0])
            _POST_IMAGE_CACHE.pop(oldest_key, None)
        _POST_IMAGE_CACHE[url] = (now, result)


def extract_post_images(
    raw_url: str,
    platform: Platform | None = None,
    ydl_info: dict[str, Any] | None = None,
    hydrate_sizes: bool = True,
    use_cache: bool = True,
) -> PostImageResult:
    """Extract all post/carousel image URLs and metadata for a social post."""
    url, detected_platform = validate_and_detect_platform(raw_url)
    plat = platform or detected_platform

    if use_cache:
        cached = _cache_get_post_images(url)
        if cached is not None:
            return cached

    images: list[ExtractedImage] = []
    seen_keys: set[str] = set()
    meta: dict[str, Any] = {}
    info_headers: dict[str, str] = {}

    if isinstance(ydl_info, dict):
        if isinstance(ydl_info.get("http_headers"), dict):
            info_headers = {
                k: v
                for k, v in ydl_info["http_headers"].items()
                if isinstance(k, str) and isinstance(v, str)
            }
        _merge_meta(
            meta,
            {
                "title": ydl_info.get("title"),
                "description": ydl_info.get("description"),
                "uploader": ydl_info.get("uploader")
                or ydl_info.get("channel")
                or ydl_info.get("uploader_id"),
                "post_id": ydl_info.get("id"),
            },
        )

    def _append_image(img: ExtractedImage) -> None:
        if not _is_usable_image_url(img.url):
            return
        key = _dedupe_image_key(img.url)
        if key in seen_keys:
            return
        seen_keys.add(key)
        images.append(img)

    # 1. Platform-specific fast structured APIs (Twitter syndication)
    if plat == Platform.TWITTER:
        tw_imgs, tw_meta = _fetch_twitter_post_media(url)
        for img in tw_imgs:
            _append_image(img)
        _merge_meta(meta, tw_meta)

    # 2. gallery-dl (accurate carousel & full-res extractor for IG/X/TikTok/FB)
    if not images:
        gdl_imgs, gdl_meta = _extract_with_gallery_dl(url)
        for img in gdl_imgs:
            _append_image(img)
        _merge_meta(meta, gdl_meta)

    # 3. Instagram embed fallback (handles login-free public IG posts & carousels)
    if not images and plat == Platform.INSTAGRAM:
        ig_imgs, ig_meta = _fetch_instagram_embed_media(url)
        for img in ig_imgs:
            _append_image(img)
        _merge_meta(meta, ig_meta)

    # 4. yt-dlp carousel entries / thumbnails
    if not images and isinstance(ydl_info, dict):
        for ydl_u in _extract_ydl_image_urls(ydl_info):
            _append_image(
                ExtractedImage(
                    url=ydl_u,
                    ext=_infer_ext_from_url(ydl_u, "jpg"),
                )
            )

    # 5. HTML fallback (TikTok photo slideshow JSON, YouTube community, og:image)
    if not images:
        html_urls, html_meta = _fetch_html_post_media(url, plat)
        for hu in html_urls:
            _append_image(
                ExtractedImage(
                    url=hu,
                    ext=_infer_ext_from_url(hu, "jpg"),
                )
            )
        _merge_meta(meta, html_meta)

    if images and hydrate_sizes:
        _hydrate_image_sizes(images, info_headers or None)

    result = PostImageResult(
        images=images,
        title=meta.get("title"),
        author=meta.get("uploader"),
        description=meta.get("description"),
        post_id=meta.get("post_id"),
        http_headers=info_headers,
    )
    if images and use_cache:
        _cache_set_post_images(url, result)
    return result


def _fetch_verified_image_bytes(
    img: ExtractedImage,
    extra_headers: dict[str, str] | None = None,
    max_bytes: int = 50 * 1024 * 1024,
) -> tuple[bytes, str, str]:
    """Download image bytes, validate via Pillow, and return (raw_bytes, ext, mime_type)."""
    headers = _default_headers()
    if extra_headers:
        headers.update(extra_headers)
    if img.http_headers:
        headers.update(img.http_headers)

    req = urllib.request.Request(img.url, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as resp:
        raw_bytes = resp.read(max_bytes + 1)
    if len(raw_bytes) > max_bytes:
        raise ValueError("Image exceeds maximum allowed download size.")

    with Image.open(BytesIO(raw_bytes)) as im:
        if im.width < 120 or im.height < 120:
            raise ValueError("Extracted image is too small to be a post photo.")
        pil_fmt = (im.format or "").upper()
        if pil_fmt in _IMAGE_EXT_BY_PIL_FORMAT:
            ext, mime = _IMAGE_EXT_BY_PIL_FORMAT[pil_fmt]
            return raw_bytes, ext, mime
        # Fallback conversion for less common image formats (e.g. BMP/TIFF/AVIF)
        buf = BytesIO()
        im.convert("RGB").save(buf, format="JPEG", quality=95)
        return buf.getvalue(), "jpg", "image/jpeg"


def download_image_post_to_temp(
    raw_url: str,
    preset: str = "image",
    index: int = 0,
) -> tuple[tempfile.TemporaryDirectory[str], Path, str, str]:
    """Download single image or zip of all carousel images into a temp directory."""
    url, platform = validate_and_detect_platform(raw_url)
    settings = get_settings()
    max_total_bytes = settings.max_download_size_mb * 1024 * 1024

    result = extract_post_images(url, platform=platform, hydrate_sizes=False, use_cache=True)
    if not result.images:
        raise ValueError("No downloadable images were found on this post. Make sure the post is public.")

    base_title = _sanitize_filename(result.title or f"{platform.value}-post")
    tmp_dir = tempfile.TemporaryDirectory(prefix="sauraclip_img_")
    try:
        out_dir = Path(tmp_dir.name)
        if preset == "images_zip":
            saved_files: list[Path] = []
            total_bytes = 0
            for idx, img in enumerate(result.images[:30]):
                try:
                    raw_bytes, ext, _ = _fetch_verified_image_bytes(
                        img, extra_headers=result.http_headers
                    )
                except Exception:
                    continue
                total_bytes += len(raw_bytes)
                if total_bytes > max_total_bytes:
                    raise ValueError(
                        f"Combined image size exceeds {settings.max_download_size_mb} MB limit."
                    )
                slide_path = out_dir / f"{base_title}_{idx + 1:02d}.{ext}"
                slide_path.write_bytes(raw_bytes)
                saved_files.append(slide_path)

            if not saved_files:
                raise ValueError("Could not download any valid images from this post.")

            zip_path = out_dir / f"{base_title}-images.zip"
            with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                for p in saved_files:
                    zf.write(p, arcname=p.name)
            return tmp_dir, zip_path, f"{base_title}-images.zip", "application/zip"

        if index < 0 or index >= len(result.images):
            raise ValueError(f"Image index {index} is out of range for this post.")

        target_img = result.images[index]
        raw_bytes, ext, mime_type = _fetch_verified_image_bytes(
            target_img, extra_headers=result.http_headers
        )
        suffix = f"_{index + 1:02d}" if len(result.images) > 1 else ""
        download_name = f"{base_title}{suffix}.{ext}"
        dest = out_dir / download_name
        dest.write_bytes(raw_bytes)
        return tmp_dir, dest, download_name, mime_type
    except Exception:
        tmp_dir.cleanup()
        raise


def _get_image_preview_lock(key: str) -> threading.Lock:
    with _IMAGE_PREVIEW_LOCKS_GUARD:
        lock = _IMAGE_PREVIEW_LOCKS.get(key)
        if lock is None:
            lock = threading.Lock()
            _IMAGE_PREVIEW_LOCKS[key] = lock
        return lock


def _prune_image_preview_cache() -> None:
    if not _IMAGE_PREVIEW_CACHE_DIR.exists():
        return
    now = time.time()
    files = [p for p in _IMAGE_PREVIEW_CACHE_DIR.iterdir() if p.is_file()]
    files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    for idx, p in enumerate(files):
        try:
            if now - p.stat().st_mtime > _IMAGE_PREVIEW_TTL_SECONDS or idx >= _IMAGE_PREVIEW_MAX_FILES:
                p.unlink(missing_ok=True)
        except OSError:
            pass


def get_or_create_image_preview_file(raw_url: str, index: int = 0) -> tuple[Path, str]:
    """Return a cached image file for inline browser preview (avoids CDN hotlink blocks)."""
    url, platform = validate_and_detect_platform(raw_url)
    key = hashlib.sha256(f"img:{url}:{index}".encode("utf-8")).hexdigest()[:24]
    lock = _get_image_preview_lock(key)

    with lock:
        _IMAGE_PREVIEW_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for ext in ("jpg", "png", "webp", "gif"):
            candidate = _IMAGE_PREVIEW_CACHE_DIR / f"{key}.{ext}"
            if candidate.is_file() and candidate.stat().st_size > 0:
                if now - candidate.stat().st_mtime <= _IMAGE_PREVIEW_TTL_SECONDS:
                    return candidate, _MIME_BY_EXT[ext]
                candidate.unlink(missing_ok=True)

        _prune_image_preview_cache()
        tmp_dir, chosen, _, mime_type = download_image_post_to_temp(
            url, preset="image", index=index
        )
        try:
            ext = chosen.suffix.lstrip(".").lower() or "jpg"
            if ext not in _MIME_BY_EXT:
                ext = "jpg"
            target = _IMAGE_PREVIEW_CACHE_DIR / f"{key}.{ext}"
            shutil.move(str(chosen), str(target))
            return target, mime_type
        finally:
            tmp_dir.cleanup()
