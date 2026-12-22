from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field


class Platform(str, Enum):
    YOUTUBE = "youtube"
    INSTAGRAM = "instagram"
    TIKTOK = "tiktok"
    FACEBOOK = "facebook"
    TWITTER = "twitter"


class ExtractMode(str, Enum):
    AUTO = "auto"
    VISUAL = "visual"
    AUDIO = "audio"


class OutputLanguage(str, Enum):
    AUTO = "auto"
    HINDI = "hi"
    URDU = "ur"
    HINGLISH = "hinglish"
    ENGLISH = "en"
    PUNJABI = "pa"
    ARABIC = "ar"
    SPANISH = "es"


class InspectRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048)


class MediaType(str, Enum):
    VIDEO = "video"
    IMAGE = "image"
    CAROUSEL = "carousel"


class MediaFormat(BaseModel):
    format_id: str
    label: str
    ext: str
    kind: str  # "video" | "audio"
    resolution: Optional[str] = None
    fps: Optional[int] = None
    filesize_mb: Optional[float] = None
    has_audio: bool = True


class ImageMediaItem(BaseModel):
    index: int
    url: str
    label: str
    ext: str = "jpg"
    width: Optional[int] = None
    height: Optional[int] = None
    filesize_mb: Optional[float] = None


class InspectResponse(BaseModel):
    platform: Platform
    url: str
    id: str
    title: str
    author: Optional[str] = None
    duration_seconds: Optional[float] = None
    thumbnail: Optional[str] = None
    is_short_form: bool = False
    media_type: MediaType = MediaType.VIDEO
    images: list[ImageMediaItem] = []
    formats: list[MediaFormat] = []


class ExtractTextRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=2048)
    mode: ExtractMode = ExtractMode.AUTO
    language: OutputLanguage = OutputLanguage.AUTO


class ExtractTextResponse(BaseModel):
    platform: Platform
    title: str
    detected_language: str
    extraction_method: str
    engine: str
    text: str
    visual_text: Optional[str] = None
    audio_text: Optional[str] = None
    audio_note: Optional[str] = None
    duration_seconds: Optional[float] = None
    frames_analyzed: int = 0
    x_share_url: str
    warnings: list[str] = []


class CapabilitiesResponse(BaseModel):
    yt_dlp_ready: bool
    ffmpeg_ready: bool
    engines: dict[str, bool]
    supported_platforms: list[Platform]
    max_extract_duration_seconds: int
