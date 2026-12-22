import anyio
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import yt_dlp

from app.config import get_settings
from app.models import (
    CapabilitiesResponse,
    ExtractTextRequest,
    ExtractTextResponse,
    InspectRequest,
    InspectResponse,
    Platform,
)
from app.services.extract_service import _redact_secrets, detect_engines, extract_text_from_video
from app.services.image_service import get_or_create_image_preview_file
from app.services.media_service import (
    download_media_to_temp,
    friendly_media_error,
    get_ffmpeg_path,
    get_or_create_preview_file,
    inspect_video,
)
from app.services.rate_limiter import SlidingWindowRateLimiter

settings = get_settings()
rate_limiter = SlidingWindowRateLimiter(settings.rate_limit_requests_per_minute)

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="Fast, free, login-free social video downloader & Shayari/Speech text extractor.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition", "Content-Length", "Content-Range", "Accept-Ranges"],
)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": settings.app_name}


@app.get("/api/capabilities", response_model=CapabilitiesResponse)
def capabilities() -> CapabilitiesResponse:
    return CapabilitiesResponse(
        yt_dlp_ready=True,
        ffmpeg_ready=get_ffmpeg_path() is not None,
        engines=detect_engines(),
        supported_platforms=[
            Platform.YOUTUBE,
            Platform.INSTAGRAM,
            Platform.TIKTOK,
            Platform.FACEBOOK,
            Platform.TWITTER,
        ],
        max_extract_duration_seconds=settings.max_extract_duration_seconds,
    )


@app.post("/api/inspect", response_model=InspectResponse)
async def inspect_endpoint(payload: InspectRequest, request: Request) -> InspectResponse:
    rate_limiter.check(request)
    try:
        return await anyio.to_thread.run_sync(inspect_video, payload.url)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(
            status_code=422,
            detail=friendly_media_error(exc, context="inspect"),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=friendly_media_error(exc, context="inspect")
        ) from exc


@app.get("/api/download")
async def download_endpoint(
    request: Request,
    background_tasks: BackgroundTasks,
    url: str = Query(..., min_length=8, max_length=2048),
    preset: str = Query(
        "best",
        pattern="^(best|2160|1440|1080|720|540|480|360|320|240|mp3|m4a|image|images_zip)$",
    ),
    index: int = Query(0, ge=0, le=50),
) -> FileResponse:
    rate_limiter.check(request)
    try:
        tmp_dir, file_path, download_name, mime_type = await anyio.to_thread.run_sync(
            download_media_to_temp, url, preset, index
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(
            status_code=422,
            detail=friendly_media_error(exc, context="download"),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=friendly_media_error(exc, context="download")
        ) from exc

    background_tasks.add_task(tmp_dir.cleanup)
    return FileResponse(
        path=str(file_path),
        filename=download_name,
        media_type=mime_type,
    )


@app.get("/api/preview")
async def preview_endpoint(
    request: Request,
    url: str = Query(..., min_length=8, max_length=2048),
    index: int | None = Query(None, ge=0, le=50),
) -> FileResponse:
    if not request.headers.get("range"):
        rate_limiter.check(request)
    try:
        if index is not None:
            file_path, mime_type = await anyio.to_thread.run_sync(
                get_or_create_image_preview_file, url, index
            )
        else:
            file_path, mime_type = await anyio.to_thread.run_sync(
                get_or_create_preview_file, url
            )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(
            status_code=422,
            detail=friendly_media_error(exc, context="preview"),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=friendly_media_error(exc, context="preview")
        ) from exc

    return FileResponse(
        path=str(file_path),
        media_type=mime_type,
    )


@app.post("/api/extract-text", response_model=ExtractTextResponse)
async def extract_text_endpoint(
    payload: ExtractTextRequest, request: Request
) -> ExtractTextResponse:
    rate_limiter.check(request)
    try:
        return await extract_text_from_video(
            payload.url, mode=payload.mode, language=payload.language
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except yt_dlp.utils.DownloadError as exc:
        raise HTTPException(
            status_code=422,
            detail=friendly_media_error(exc, context="extract"),
        ) from exc
    except Exception as exc:
        raise HTTPException(
            status_code=500, detail=f"Text extraction failed: {_redact_secrets(str(exc))}"
        ) from exc
