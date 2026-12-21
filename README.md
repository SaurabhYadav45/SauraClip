# SauraClip

A free, login-free social media video downloader and AI Shayari & Speech text extractor with 1-click sharing to X.

## Features

1. **Multi-Platform Video & Audio Downloader**
   - Supports **YouTube (Videos & Shorts)**, **Instagram (Reels & Posts)**, **TikTok**, **Facebook (Watch & Reels)**, and **X (Twitter)**.
   - Downloads merged **MP4 (up to 1080p)** or **MP3 audio** cleanly using `yt-dlp` + `ffmpeg`.
2. **Shayari & Speech Text Extractor (`Shorts` / `Reels`)**
   - **On-Screen Text (OCR / Vision):** Samples distinct keyframes from music-only Shayari Reels and extracts text cleanly without watermarks or duplicate lines.
   - **Spoken Audio (Speech-to-Text):** Transcribes spoken explanations or recited Shayari in **Hindi, Urdu, Hinglish, English, Punjabi, Arabic, or Spanish**.
   - **Copy & Post Directly to X:** Includes one-click copy, `.txt` export, direct X posting, and RTL rendering for Urdu/Arabic.
3. **SEO & Modern Responsive UI**
   - Server-rendered Next.js pages with dedicated landing routes (`/youtube-video-downloader`, `/instagram-reels-downloader`, `/tiktok-video-downloader`, `/facebook-video-downloader`, `/twitter-video-downloader`, `/reels-shayari-text-extractor`), `sitemap.xml`, `robots.txt`, and JSON-LD structured data.

---

## Local Development

### 1. Start the Backend (`FastAPI`)

```powershell
cd backend
copy .env.example .env
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

**AI Configuration (`backend/.env`)**:
- Set `OPENAI_API_KEY` (defaults `gpt-6.1-terra` for primary Vision OCR and `gpt-transcribe` for audio transcription).
- Set `DEEPSEEK_API_KEY` (default `deepseek-flash`) for Vision OCR fallback.

### 2. Start the Frontend (`Next.js`)

```powershell
cd frontend
npm run dev
```

Open `http://localhost:3000`.

### 3. Open on Another Device (Phone / Tablet on Same Wi-Fi)

`npm run dev` binds to `0.0.0.0:3000` so other devices on the same network can access it:
1. Find your PC's IPv4 address (`ipconfig` in PowerShell, e.g. `10.185.135.180`).
2. On your phone/tablet (connected to the same Wi-Fi), open `http://<YOUR-PC-IP>:3000` (not `localhost`).
3. If Windows Defender Firewall blocks the connection, allow port `3000` in an Administrator PowerShell:
   ```powershell
   New-NetFirewallRule -DisplayName "SauraClip Frontend 3000" -Direction Inbound -Protocol TCP -LocalPort 3000 -Action Allow
   ```

## Running Tests

```powershell
backend\.venv\Scripts\python.exe -m pytest backend\tests
```
