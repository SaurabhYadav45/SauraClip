import base64
import json
import re
import subprocess
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx
from PIL import Image, ImageOps

from app.config import get_settings
from app.models import ExtractMode, ExtractTextResponse, OutputLanguage
from app.services.media_service import download_for_extraction, get_ffmpeg_path

_TAG_RE = re.compile(r"<[^>]+>")
_TIMESTAMP_RE = re.compile(r"^\d{1,2}:\d{2}(:\d{2})?[.,]\d{3}\s*-->\s*.*$")
_PURE_INDEX_RE = re.compile(r"^\d+$")
_FFMPEG_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_QUERY_KEY_RE = re.compile(r"([?&](?:key|api_key|token|access_token)=)[^&\s'\"]+", re.IGNORECASE)
_BEARER_RE = re.compile(r"(Bearer\s+)[^\s'\"]+", re.IGNORECASE)
_API_TOKEN_RE = re.compile(r"\b(?:AIza[0-9A-Za-z_-]{10,}|sk-[0-9A-Za-z_-]{10,})")

_LANGUAGE_NAMES: dict[OutputLanguage, str] = {
    OutputLanguage.AUTO: "Auto-detect (keep the exact original language and script)",
    OutputLanguage.HINDI: "Hindi in Devanagari script (हिन्दी)",
    OutputLanguage.URDU: "Urdu in Nastaliq/Arabic script (اردو)",
    OutputLanguage.HINGLISH: "Hinglish in Roman script",
    OutputLanguage.ENGLISH: "English",
    OutputLanguage.PUNJABI: "Punjabi (Gurmukhi or Shahmukhi matching source)",
    OutputLanguage.ARABIC: "Arabic",
    OutputLanguage.SPANISH: "Spanish",
}


def detect_engines() -> dict[str, bool]:
    settings = get_settings()
    return {
        "deepseek": bool(settings.deepseek_api_key.strip()),
        "openai": bool(settings.openai_api_key.strip()),
        "captions": True,
    }


def build_x_share_url(text: str) -> str:
    cleaned = text.strip()
    if len(cleaned) > 275:
        cleaned = cleaned[:272].rstrip() + "..."
    return f"https://x.com/intent/tweet?text={quote(cleaned)}"


def _parse_subtitle_file(sub_path: Path) -> str:
    raw = sub_path.read_text(encoding="utf-8", errors="ignore")
    lines: list[str] = []
    seen: set[str] = set()

    for raw_line in raw.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith(("WEBVTT", "Kind:", "Language:", "NOTE")):
            continue
        if _TIMESTAMP_RE.match(line) or _PURE_INDEX_RE.match(line):
            continue
        line = _TAG_RE.sub("", line).strip()
        if not line:
            continue
        # Remove consecutive duplicate rolling subtitle lines
        norm = line.lower()
        if norm not in seen:
            seen.add(norm)
            lines.append(line)

    return "\n".join(lines).strip()


def _probe_video_duration(ffmpeg_exe: str, video_path: Path) -> float | None:
    try:
        proc = subprocess.run(
            [ffmpeg_exe, "-i", str(video_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="ignore",
            check=False,
            timeout=10,
        )
    except Exception:
        return None
    match = _FFMPEG_DURATION_RE.search(proc.stderr or "")
    if not match:
        return None
    hours, minutes, seconds = int(match.group(1)), int(match.group(2)), float(match.group(3))
    total = hours * 3600 + minutes * 60 + seconds
    return total if total > 0 else None


def _extract_keyframes(
    video_path: Path,
    out_dir: Path,
    max_frames: int = 12,
    duration_hint: float | None = None,
) -> list[Path]:
    ffmpeg_exe = get_ffmpeg_path()
    if not ffmpeg_exe:
        return []

    raw_frames_dir = out_dir / "frames_raw"
    raw_frames_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(raw_frames_dir / "frame_%03d.jpg")

    duration = (
        float(duration_hint)
        if isinstance(duration_hint, (int, float)) and duration_hint > 0
        else _probe_video_duration(ffmpeg_exe, video_path)
    )
    interval = max(1.0, duration / 24.0) if duration else 1.5

    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(video_path),
        "-vf",
        f"fps=1/{interval:.3f},scale='min(1280,iw)':-2",
        "-q:v",
        "2",
        "-frames:v",
        "28",
        pattern,
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=45)

    candidates = sorted(raw_frames_dir.glob("frame_*.jpg"))
    if not candidates:
        return []

    # Deduplicate nearly identical frames across the full clip using 16x16 grayscale MAD
    distinct: list[Path] = []
    prev_pixels: list[int] | None = None

    for frame in candidates:
        try:
            with Image.open(frame) as img:
                thumb = ImageOps.grayscale(img).resize((16, 16))
                pixels = list(thumb.getdata())
        except Exception:
            continue

        if prev_pixels is None:
            distinct.append(frame)
            prev_pixels = pixels
        else:
            mad = sum(abs(a - b) for a, b in zip(prev_pixels, pixels)) / len(pixels)
            if mad >= 3.5:
                distinct.append(frame)
                prev_pixels = pixels

    if len(distinct) <= max_frames:
        return distinct

    # Uniformly sample across the full duration instead of truncating the second half
    return [
        distinct[round(i * (len(distinct) - 1) / (max_frames - 1))]
        for i in range(max_frames)
    ]


def _extract_audio_mp3(video_path: Path, out_dir: Path) -> Path | None:
    ffmpeg_exe = get_ffmpeg_path()
    if not ffmpeg_exe:
        return None
    audio_path = out_dir / "audio.mp3"
    cmd = [
        ffmpeg_exe,
        "-y",
        "-i",
        str(video_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "24000",
        "-b:a",
        "96k",
        str(audio_path),
    ]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False, timeout=45)
    if audio_path.exists() and audio_path.stat().st_size > 1024:
        return audio_path
    return None


def _clean_json_text(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
        cleaned = re.sub(r"\n?```$", "", cleaned).strip()
    return json.loads(cleaned)


def _redact_secrets(message: str) -> str:
    """Mask API keys or bearer tokens if they ever appear in error text."""
    cleaned = _QUERY_KEY_RE.sub(r"\1[REDACTED]", message)
    cleaned = _BEARER_RE.sub(r"\1[REDACTED]", cleaned)
    return _API_TOKEN_RE.sub("[REDACTED]", cleaned)


def _format_provider_error(exc: Exception) -> str:
    """Format upstream provider errors concisely without exposing request URLs or keys."""
    if isinstance(exc, httpx.HTTPStatusError):
        resp = exc.response
        reason = f" {resp.reason_phrase}" if resp.reason_phrase else ""
        detail = ""
        try:
            body = resp.json()
            if isinstance(body, dict):
                err = body.get("error")
                if isinstance(err, dict) and err.get("message"):
                    detail = f": {err['message']}"
                elif isinstance(err, str):
                    detail = f": {err}"
        except Exception:
            pass
        return _redact_secrets(f"HTTP {resp.status_code}{reason}{detail}")
    return _redact_secrets(str(exc))


async def _openai_transcribe_audio(
    audio_path: Path,
    language: OutputLanguage,
    hint_text: str = "",
) -> tuple[str, str]:
    settings = get_settings()
    url = "https://api.openai.com/v1/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    form_data: dict[str, str] = {
        "model": settings.openai_transcribe_model,
        "response_format": "json",
    }
    if language in (
        OutputLanguage.HINDI,
        OutputLanguage.URDU,
        OutputLanguage.ENGLISH,
        OutputLanguage.PUNJABI,
        OutputLanguage.ARABIC,
        OutputLanguage.SPANISH,
    ):
        form_data["language"] = language.value

    cleaned_hint = " ".join(hint_text.split()).strip()
    if cleaned_hint:
        form_data["prompt"] = cleaned_hint[:320]

    async with httpx.AsyncClient(timeout=60.0) as client:
        with audio_path.open("rb") as f:
            files = {"file": ("audio.mp3", f, "audio/mpeg")}
            resp = await client.post(url, headers=headers, data=form_data, files=files)
            resp.raise_for_status()
            data = resp.json()

    detected = str(
        data.get("language") or (language.value if language != OutputLanguage.AUTO else "Auto")
    )
    return str(data.get("text") or "").strip(), detected


async def _chat_completions_extract_visual(
    endpoint: str,
    api_key: str,
    model: str,
    frames: list[Path],
    language: OutputLanguage,
    image_detail: str | None = None,
) -> tuple[str, str]:
    lang_hint = _LANGUAGE_NAMES[language]
    prompt = (
        "Extract all meaningful text (quotes, poetry, burned-in captions/subtitles, or notes) from these sequential social post images or video frames.\n"
        "Rules:\n"
        "1. Read EVERY word carefully, including small overlaid subtitles/captions.\n"
        "2. Ignore social media handles (@username), UI icons, timestamps, and watermarks.\n"
        "3. Merge multi-slide/sequential lines cleanly in chronological order without repeating duplicate lines.\n"
        "4. Preserve poetic line breaks and proper nouns accurately.\n"
        f"5. Output script/language instruction: {lang_hint}.\n"
        "6. If there is no meaningful on-screen text, return an empty string for text.\n"
        'Return strict JSON only. Example JSON output:\n'
        '{"detected_language": "Hindi", "text": "..."}'
    )
    content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for frame in frames:
        b64 = base64.b64encode(frame.read_bytes()).decode("ascii")
        image_url_obj: dict[str, str] = {"url": f"data:image/jpeg;base64,{b64}"}
        if image_detail:
            image_url_obj["detail"] = image_detail
        content.append({"type": "image_url", "image_url": image_url_obj})

    payload = {
        "model": model,
        "messages": [{"role": "user", "content": content}],
        "response_format": {"type": "json_object"},
    }
    headers = {"Authorization": f"Bearer {api_key}"}

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(endpoint, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    parsed = _clean_json_text(data["choices"][0]["message"]["content"])
    return str(parsed.get("text") or "").strip(), str(parsed.get("detected_language") or "Unknown")


async def _deepseek_extract_visual(frames: list[Path], language: OutputLanguage) -> tuple[str, str]:
    settings = get_settings()
    return await _chat_completions_extract_visual(
        endpoint="https://api.deepseek.com/chat/completions",
        api_key=settings.deepseek_api_key,
        model=settings.deepseek_model,
        frames=frames,
        language=language,
    )


async def _openai_extract_visual(frames: list[Path], language: OutputLanguage) -> tuple[str, str]:
    settings = get_settings()
    return await _chat_completions_extract_visual(
        endpoint="https://api.openai.com/v1/chat/completions",
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        frames=frames,
        language=language,
        image_detail="high",
    )


_NOISE_TRANSCRIPTS = {
    "thank you",
    "thanks for watching",
    "thank you for watching",
    "thanks",
    "bye",
    "bye bye",
    "music",
    "subtitles by",
    "amara org",
    "you",
}


def _is_instrumental_hallucination(text: str) -> bool:
    cleaned = re.sub(r"[^\w\s]", "", text.lower()).strip()
    if not cleaned:
        return True
    if cleaned in _NOISE_TRANSCRIPTS:
        return True
    return len(cleaned) <= 2


async def _filter_and_refine_audio_speech(
    audio_text: str,
    visual_text: str,
    title: str,
    language: OutputLanguage,
    engines: dict[str, bool],
) -> tuple[bool, str, str, str]:
    """
    Distinguish spoken voice from sung background songs/music filler.
    When real speech exists, proofread misheard words against visual_text without merging boxes.
    Returns (is_speech, cleaned_audio_text, detected_language, note).
    """
    if _is_instrumental_hallucination(audio_text):
        return False, "", "", "Only background music or ambient audio detected — no spoken voice."

    settings = get_settings()
    candidates: list[tuple[str, str, str]] = []
    if engines.get("openai"):
        candidates.append(
            ("https://api.openai.com/v1/chat/completions", settings.openai_api_key, settings.openai_model)
        )
    if engines.get("deepseek"):
        candidates.append(
            ("https://api.deepseek.com/chat/completions", settings.deepseek_api_key, settings.deepseek_model)
        )
    if not candidates:
        return True, audio_text, "", ""

    lang_hint = _LANGUAGE_NAMES[language]
    visual_context = visual_text.strip() or "(none)"
    prompt = (
        "You are analyzing an audio transcript from a short social media video.\n"
        "Your job is TWO things:\n"
        "1. Decide if the audio is REAL SPOKEN VOICE (`is_speech: true`) OR a BACKGROUND SONG / MUSIC (`is_speech: false`).\n"
        "   - Set `is_speech: false` if the transcript is sung background song lyrics (film/pop/rap/romantic song playing behind a quote or visual reel), humming, or instrumental hallucination.\n"
        "   - Set `is_speech: true` if someone is speaking, narrating, explaining, interviewing, or reciting spoken-word poetry/shayari.\n"
        "2. If `is_speech: true`, lightly proofread the spoken transcript:\n"
        "   - Use the on-screen visual reference ONLY to fix misheard proper nouns, names, or words (do NOT prepend or merge unrelated on-screen titles/banners into the spoken transcript).\n"
        "   - Preserve exact spoken wording; NEVER summarize or invent.\n"
        f"   - Output script/language instruction: {lang_hint}.\n"
        'Return strict JSON only: {"is_speech": true, "detected_language": "...", "text": "..."}\n\n'
        f"VIDEO TITLE: {title}\n"
        f"ON-SCREEN VISUAL REFERENCE:\n{visual_context}\n\n"
        f"AUDIO TRANSCRIPT:\n{audio_text}"
    )

    for endpoint, api_key, model in candidates:
        try:
            payload = {
                "model": model,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
            }
            headers = {"Authorization": f"Bearer {api_key}"}
            async with httpx.AsyncClient(timeout=45.0) as client:
                resp = await client.post(endpoint, headers=headers, json=payload)
                resp.raise_for_status()
                data = resp.json()
            parsed = _clean_json_text(data["choices"][0]["message"]["content"])
            is_speech = bool(parsed.get("is_speech", True))
            cleaned = str(parsed.get("text") or "").strip()
            detected_lang = str(parsed.get("detected_language") or "").strip()
            if not is_speech:
                return (
                    False,
                    "",
                    "",
                    "Background music or song detected — no spoken voice extracted.",
                )
            if cleaned:
                return True, cleaned, detected_lang, ""
        except Exception:
            continue

    return True, audio_text, "", ""


def _format_failed_providers(failures: list[tuple[str, str]]) -> str:
    parts = [f"{name} failed ({reason})" for name, reason in failures]
    if len(parts) == 1:
        return parts[0]
    if len(parts) == 2:
        return f"{parts[0]} and {parts[1]}"
    return ", ".join(parts[:-1]) + f", and {parts[-1]}"


async def _run_provider_chain(
    task_label: str,
    providers: list[tuple[str, str, str, Callable[..., Awaitable[tuple[str, str]]]]],
    engines: dict[str, bool],
    *args: Any,
) -> tuple[str, str, str, list[tuple[str, str]], str | None]:
    failures: list[tuple[str, str]] = []
    for key, display_name, engine_label, fn in providers:
        if not engines[key]:
            continue
        try:
            text, lang = await fn(*args)
            summary = None
            if failures:
                summary = (
                    f"{task_label}: {_format_failed_providers(failures)}; "
                    f"{display_name} worked and completed the task."
                )
            return text, lang, engine_label, failures, summary
        except Exception as exc:
            failures.append((display_name, _format_provider_error(exc)))
    return "", "", "", failures, None


async def extract_text_from_video(
    raw_url: str,
    mode: ExtractMode = ExtractMode.AUTO,
    language: OutputLanguage = OutputLanguage.AUTO,
) -> ExtractTextResponse:
    settings = get_settings()
    engines = detect_engines()
    warnings: list[str] = []

    with tempfile.TemporaryDirectory(prefix="sauraclip_ext_") as tmp:
        work_dir = Path(tmp)
        platform, info, video_path, image_paths, sub_paths = download_for_extraction(
            raw_url, work_dir, settings.max_extract_duration_seconds
        )
        title = str(info.get("title") or f"{platform.value.title()} Post")
        duration = info.get("duration")

        audio_only_exts = {".mp3", ".m4a", ".aac", ".opus", ".ogg", ".wav"}
        has_real_video = bool(video_path and video_path.suffix.lower() not in audio_only_exts)

        frames: list[Path] = []
        audio_path: Path | None = None
        if video_path:
            if mode in (ExtractMode.AUTO, ExtractMode.VISUAL) and has_real_video:
                frames = _extract_keyframes(
                    video_path,
                    work_dir,
                    duration_hint=float(duration) if isinstance(duration, (int, float)) else None,
                )
            if mode in (ExtractMode.AUTO, ExtractMode.AUDIO):
                audio_path = _extract_audio_mp3(video_path, work_dir)

        if image_paths and mode in (ExtractMode.AUTO, ExtractMode.VISUAL):
            frames = (frames + image_paths)[:12]

        is_image_only_post = bool(image_paths) and not has_real_video and audio_path is None

        visual_text = ""
        visual_lang = ""
        visual_engine = ""

        audio_text = ""
        audio_lang = ""
        audio_engine = ""

        # 1. Visual Text (On-screen quotes / text / image posts) — OpenAI primary, DeepSeek fallback
        if mode in (ExtractMode.AUTO, ExtractMode.VISUAL) and frames:
            visual_providers = [
                ("openai", f"ChatGPT ({settings.openai_model})", f"OpenAI Vision ({settings.openai_model})", _openai_extract_visual),
                ("deepseek", f"DeepSeek ({settings.deepseek_model})", f"DeepSeek Vision ({settings.deepseek_model})", _deepseek_extract_visual),
            ]
            has_visual_key = any(engines[k] for k, _, _, _ in visual_providers)
            if not has_visual_key:
                warnings.append(
                    "No visual OCR API key configured. Set OPENAI_API_KEY or DEEPSEEK_API_KEY in backend/.env."
                )
            else:
                (
                    visual_text,
                    visual_lang,
                    visual_engine,
                    visual_failures,
                    visual_summary,
                ) = await _run_provider_chain(
                    "Visual OCR", visual_providers, engines, frames, language
                )
                if visual_summary:
                    warnings.append(visual_summary)
                elif visual_failures:
                    warnings.append(f"Visual OCR: {_format_failed_providers(visual_failures)}.")

        # 2. Spoken Audio (Speech / Voiceovers / Recited poetry — songs/music excluded)
        audio_note: str | None = None
        if mode in (ExtractMode.AUTO, ExtractMode.AUDIO):
            audio_failures: list[tuple[str, str]] = []
            if audio_path:
                audio_hint = visual_text or str(info.get("description") or "")
                audio_providers = [
                    (
                        "openai",
                        f"ChatGPT ({settings.openai_transcribe_model})",
                        f"OpenAI ({settings.openai_transcribe_model})",
                        (lambda ap, lang, h=audio_hint: _openai_transcribe_audio(ap, lang, hint_text=h))
                        if audio_hint.strip()
                        else _openai_transcribe_audio,
                    ),
                ]
                (
                    audio_text,
                    audio_lang,
                    audio_engine,
                    audio_failures,
                    audio_summary,
                ) = await _run_provider_chain(
                    "Spoken Audio", audio_providers, engines, audio_path, language
                )
                if audio_summary:
                    warnings.append(audio_summary)

            # Fallback to platform captions/subtitles if available and audio transcription failed or wasn't run
            if not audio_text and sub_paths:
                parsed_subs = _parse_subtitle_file(sub_paths[0])
                if parsed_subs:
                    audio_text = parsed_subs
                    audio_lang = "Platform Captions"
                    audio_engine = "Video Subtitles / Auto-Captions"
                    if audio_failures:
                        warnings.append(
                            f"Spoken Audio: {_format_failed_providers(audio_failures)}; "
                            "Video Subtitles / Auto-Captions worked and completed the task."
                        )
            elif not audio_text and audio_failures:
                warnings.append(f"Spoken Audio: {_format_failed_providers(audio_failures)}.")
            elif not audio_text and is_image_only_post and mode == ExtractMode.AUDIO:
                warnings.append(
                    "This post contains images only and has no spoken audio track. Switch to Smart Auto or On-Screen Text."
                )
            elif (
                not audio_text
                and not is_image_only_post
                and not engines["openai"]
            ):
                warnings.append(
                    "No speech-to-text engine configured and this video has no embedded captions. Set OPENAI_API_KEY in backend/.env."
                )

            if audio_text:
                is_speech, refined_audio, refined_lang, filter_note = (
                    await _filter_and_refine_audio_speech(
                        audio_text, visual_text, title, language, engines
                    )
                )
                if is_speech:
                    audio_text = refined_audio
                    if refined_lang:
                        audio_lang = refined_lang
                else:
                    audio_text = ""
                    audio_lang = ""
                    audio_engine = ""
                    audio_note = filter_note
            elif audio_path and not audio_failures and not is_image_only_post:
                audio_note = "No spoken voice detected in this video."

        # 3. Choose final combined presentation
        final_text = ""
        method = ""
        engine_used = ""
        detected_language = "Auto"

        if mode == ExtractMode.VISUAL:
            final_text = visual_text
            method = "Post Image Text (Visual OCR)" if is_image_only_post else "On-Screen Text (Visual OCR)"
            engine_used = visual_engine or "Visual OCR"
            detected_language = visual_lang or "Auto"
        elif mode == ExtractMode.AUDIO:
            final_text = audio_text
            method = "Spoken Audio (Speech-to-Text)"
            engine_used = audio_engine or "Speech-to-Text"
            detected_language = audio_lang or "Auto"
        else:
            if visual_text and audio_text:
                final_text = audio_text if len(audio_text) >= len(visual_text) else visual_text
                method = "Dual Extraction (Written + Spoken Voice)"
                if visual_engine and audio_engine and visual_engine != audio_engine:
                    engine_used = f"{visual_engine} + {audio_engine}"
                else:
                    engine_used = visual_engine or audio_engine or "Dual Engine"
                detected_language = audio_lang or visual_lang or "Auto"
            elif visual_text:
                final_text = visual_text
                method = "Post Image Text (Visual OCR)" if is_image_only_post else "On-Screen Text (Quotes / Captions)"
                engine_used = visual_engine or "Visual OCR"
                detected_language = visual_lang or "Auto"
            elif audio_text:
                final_text = audio_text
                method = "Spoken Audio (Speech-to-Text)"
                engine_used = audio_engine or "Speech-to-Text"
                detected_language = audio_lang or "Auto"
            else:
                # Graceful fallback to video description if neither OCR nor Speech returned text
                desc = str(info.get("description") or "").strip()
                if desc and not audio_note:
                    final_text = desc[:1200]
                    method = "Video Caption / Description Fallback"
                    engine_used = "Platform Metadata"
                    warnings.append(
                        "Could not extract frame text or speech with current engines; showing the post caption/description instead."
                    )
                else:
                    method = "No Text Detected"
                    engine_used = visual_engine or audio_engine or "None Configured"

        return ExtractTextResponse(
            platform=platform,
            title=title,
            detected_language=detected_language,
            extraction_method=method,
            engine=engine_used,
            text=final_text,
            visual_text=visual_text or None,
            audio_text=audio_text or None,
            audio_note=audio_note,
            duration_seconds=float(duration) if isinstance(duration, (int, float)) else None,
            frames_analyzed=len(frames),
            x_share_url=build_x_share_url(final_text),
            warnings=warnings,
        )
