from urllib.parse import urlparse
from app.models import Platform


_PLATFORM_HOSTS: dict[Platform, tuple[str, ...]] = {
    Platform.YOUTUBE: (
        "youtube.com",
        "www.youtube.com",
        "m.youtube.com",
        "music.youtube.com",
        "youtu.be",
    ),
    Platform.INSTAGRAM: (
        "instagram.com",
        "www.instagram.com",
        "m.instagram.com",
        "instagr.am",
    ),
    Platform.TIKTOK: (
        "tiktok.com",
        "www.tiktok.com",
        "m.tiktok.com",
        "vm.tiktok.com",
        "vt.tiktok.com",
        "tiktokv.com",
        "www.tiktokv.com",
    ),
    Platform.FACEBOOK: (
        "facebook.com",
        "www.facebook.com",
        "m.facebook.com",
        "web.facebook.com",
        "fb.watch",
        "fb.com",
        "www.fb.com",
    ),
    Platform.TWITTER: (
        "twitter.com",
        "www.twitter.com",
        "mobile.twitter.com",
        "x.com",
        "www.x.com",
        "mobile.x.com",
    ),
}


def validate_and_detect_platform(raw_url: str) -> tuple[str, Platform]:
    """Validate an incoming video URL and return (normalized_url, Platform)."""
    url = raw_url.strip()
    if not url:
        raise ValueError("Please paste a video link.")

    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"

    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Invalid URL format. Please paste a full video link.")

    hostname = (parsed.hostname or "").lower().strip(".")
    if not hostname or hostname in ("localhost", "127.0.0.1", "0.0.0.0"):
        raise ValueError("Unsupported or private host URL.")

    for platform, hosts in _PLATFORM_HOSTS.items():
        if hostname in hosts or any(hostname.endswith(f".{h}") for h in hosts):
            return url, platform

    raise ValueError(
        "Unsupported platform. Please paste a YouTube, Instagram, TikTok, Facebook, or Twitter/X video link."
    )


def looks_like_short_form(url: str, duration_seconds: float | None = None) -> bool:
    lower = url.lower()
    if any(
        token in lower
        for token in ("/shorts/", "/reel/", "/reels/", "fb.watch", "tiktok.com/", "tiktokv.com/")
    ):
        return True
    if duration_seconds is not None and duration_seconds <= 120:
        return True
    return False
