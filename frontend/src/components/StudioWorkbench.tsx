"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Archive,
  AudioLines,
  Check,
  ChevronLeft,
  ChevronRight,
  ClipboardPaste,
  Clock,
  Copy,
  Download,
  ExternalLink,
  Eye,
  FileDown,
  FileText,
  Film,
  Image as ImageIcon,
  Languages,
  Loader2,
  Music,
  Play,
  Share2,
  Sparkles,
  Video,
  X,
  Zap,
} from "lucide-react";
import {
  PLATFORM_META,
  buildXIntentUrl,
  detectPlatformFromUrl,
  formatDuration,
  isLikelyRtl,
} from "@/lib/platform";
import { PlatformIcon } from "./PlatformIcons";
import type {
  ExtractMode,
  ExtractTextResponse,
  InspectResponse,
  OutputLanguage,
  Platform,
} from "@/lib/types";

const DIRECT_BACKEND_URL = (process.env.NEXT_PUBLIC_BACKEND_URL || "").replace(/\/+$/, "");

interface StudioWorkbenchProps {
  defaultTab?: "download" | "extract";
  focusPlatform?: Platform;
}

const LANGUAGE_OPTIONS: { value: OutputLanguage; label: string }[] = [
  { value: "auto", label: "Auto-detect (Original Script)" },
  { value: "hi", label: "Hindi (हिन्दी — Devanagari)" },
  { value: "ur", label: "Urdu (اردو — Nastaliq)" },
  { value: "hinglish", label: "Hinglish (Roman)" },
  { value: "en", label: "English" },
  { value: "pa", label: "Punjabi" },
  { value: "ar", label: "Arabic" },
  { value: "es", label: "Spanish" },
];

const MODE_OPTIONS: {
  value: ExtractMode;
  label: string;
  hint: string;
  icon: React.ComponentType<{ className?: string }>;
}[] = [
  {
    value: "auto",
    label: "Smart Auto",
    hint: "Checks both on-screen text & spoken words",
    icon: Sparkles,
  },
  {
    value: "visual",
    label: "On-Screen Text",
    hint: "Best for quotes, captions & poetry on screen",
    icon: Eye,
  },
  {
    value: "audio",
    label: "Spoken Audio",
    hint: "Best for speech, voiceovers & conversations",
    icon: AudioLines,
  },
];

export function StudioWorkbench({
  defaultTab = "download",
  focusPlatform,
}: StudioWorkbenchProps) {
  const [activeTab, setActiveTab] = useState<"download" | "extract">(defaultTab);
  const [url, setUrl] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Download state
  const [inspectData, setInspectData] = useState<InspectResponse | null>(null);
  const [downloadingPreset, setDownloadingPreset] = useState<string | null>(null);
  const [playingPreview, setPlayingPreview] = useState(false);
  const [previewBuffering, setPreviewBuffering] = useState(false);
  const [selectedImageIndex, setSelectedImageIndex] = useState(0);

  // Text extraction state
  const [extractMode, setExtractMode] = useState<ExtractMode>("auto");
  const [outputLanguage, setOutputLanguage] = useState<OutputLanguage>("auto");
  const [extractData, setExtractData] = useState<ExtractTextResponse | null>(null);
  const [lastExtractMode, setLastExtractMode] = useState<ExtractMode>("auto");
  const [visualText, setVisualText] = useState("");
  const [audioText, setAudioText] = useState("");
  const [copiedBox, setCopiedBox] = useState<"visual" | "audio" | null>(null);
  const extractResultRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!extractData || activeTab !== "extract") return;
    const frameId = requestAnimationFrame(() => {
      extractResultRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
    return () => cancelAnimationFrame(frameId);
  }, [extractData, activeTab]);

  const detectedPlatform = useMemo(() => detectPlatformFromUrl(url), [url]);
  const placeholderText = focusPlatform
    ? PLATFORM_META[focusPlatform].placeholder
    : "Paste YouTube, Instagram post/reel, TikTok, Facebook, or X link...";

  const isVisualRtl = useMemo(() => isLikelyRtl(visualText), [visualText]);
  const isAudioRtl = useMemo(() => isLikelyRtl(audioText), [audioText]);

  async function handlePasteFromClipboard() {
    if (!navigator.clipboard?.readText) {
      setError("Paste button requires HTTPS or localhost. Please tap the link box and paste directly.");
      return;
    }
    try {
      const clip = await navigator.clipboard.readText();
      if (clip) {
        setUrl(clip.trim());
        setError(null);
      }
    } catch {
      setError("Clipboard access was blocked by the browser. Please paste with Ctrl+V / Cmd+V.");
    }
  }

  async function readJsonResponse<T>(res: Response, fallbackMsg: string): Promise<T> {
    const text = await res.text();
    let parsed: Record<string, unknown> | null = null;
    try {
      parsed = text ? (JSON.parse(text) as Record<string, unknown>) : null;
    } catch {
      parsed = null;
    }
    if (!res.ok) {
      const detail =
        parsed && typeof parsed.detail === "string" ? parsed.detail : null;
      throw new Error(
        detail ||
          `${fallbackMsg} (HTTP ${res.status}). If you just rebuilt the app, restart the Next.js & FastAPI servers.`
      );
    }
    if (!parsed) {
      throw new Error(
        `Unexpected server response (HTTP ${res.status}). Please make sure the Next.js dev server is restarted and FastAPI is running.`
      );
    }
    return parsed as unknown as T;
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) {
      setError("Please paste a YouTube, Instagram, TikTok, Facebook, or X video link first.");
      return;
    }

    setError(null);
    setLoading(true);

    try {
      if (activeTab === "download") {
        setInspectData(null);
        setPlayingPreview(false);
        setPreviewBuffering(false);
        setSelectedImageIndex(0);
        const res = await fetch("/api/inspect", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ url: trimmed }),
        });
        const data = await readJsonResponse<InspectResponse>(
          res,
          "Unable to inspect this media link"
        );
        setInspectData(data);
      } else {
        setExtractData(null);
        const res = await fetch("/api/extract-text", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            url: trimmed,
            mode: extractMode,
            language: outputLanguage,
          }),
        });
        const result = await readJsonResponse<ExtractTextResponse>(
          res,
          "Unable to extract text from this video"
        );
        setExtractData(result);
        setLastExtractMode(extractMode);
        const fallbackCaption =
          !result.visual_text && !result.audio_text && result.text ? result.text : "";
        setVisualText(result.visual_text || fallbackCaption);
        setAudioText(result.audio_text || "");
        setCopiedBox(null);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong. Please try again.");
    } finally {
      setLoading(false);
    }
  }

  function parseFilenameFromDisposition(
    disposition: string | null,
    fallback: string
  ): string {
    if (!disposition) return fallback;
    const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/i);
    if (utf8Match?.[1]) {
      try {
        return decodeURIComponent(utf8Match[1].trim().replace(/^["']|["']$/g, ""));
      } catch {
        // fallback to basic filename parsing
      }
    }
    const basicMatch = disposition.match(/filename="?([^";]+)"?/i);
    return basicMatch?.[1]?.trim() || fallback;
  }

  async function triggerDownload(preset: string, ext = "mp4", index?: number) {
    if (!inspectData || downloadingPreset) return;
    setError(null);
    const busyKey = index !== undefined ? `${preset}:${index}` : preset;
    setDownloadingPreset(busyKey);
    const indexQuery = index !== undefined ? `&index=${index}` : "";
    const downloadUrl = `${DIRECT_BACKEND_URL}/api/download?url=${encodeURIComponent(inspectData.url)}&preset=${encodeURIComponent(preset)}${indexQuery}`;

    try {
      const res = await fetch(downloadUrl);
      if (!res.ok) {
        let message = "Download failed. Please try another quality or try again.";
        try {
          const errData = await res.json();
          if (errData?.detail) message = String(errData.detail);
        } catch {
          // ignore non-JSON error body
        }
        throw new Error(message);
      }

      const blob = await res.blob();
      const safeTitle =
        inspectData.title.replace(/[^a-zA-Z0-9._ -]+/g, "").trim().slice(0, 60) ||
        "sauraclip-media";
      const fileName = parseFilenameFromDisposition(
        res.headers.get("content-disposition"),
        `${safeTitle}.${ext}`
      );

      const blobUrl = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = blobUrl;
      link.download = fileName;
      document.body.appendChild(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(blobUrl), 10000);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Download failed. Please try again.");
    } finally {
      setDownloadingPreset(null);
    }
  }

  function fallbackCopyToClipboard(text: string): boolean {
    const textarea = document.createElement("textarea");
    textarea.value = text;
    textarea.setAttribute("readonly", "");
    textarea.style.position = "fixed";
    textarea.style.top = "-9999px";
    textarea.style.left = "-9999px";
    document.body.appendChild(textarea);
    textarea.focus();
    textarea.select();
    textarea.setSelectionRange(0, text.length);
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } finally {
      document.body.removeChild(textarea);
    }
    return ok;
  }

  async function copyBoxText(boxKey: "visual" | "audio", text: string) {
    if (!text.trim()) return;
    let copiedOk = false;
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
        copiedOk = true;
      }
    } catch {
      copiedOk = false;
    }
    if (!copiedOk) {
      copiedOk = fallbackCopyToClipboard(text);
    }
    if (copiedOk) {
      setCopiedBox(boxKey);
      setTimeout(() => setCopiedBox((prev) => (prev === boxKey ? null : prev)), 2000);
    } else {
      setError("Copy was blocked by the browser. Please select the text and copy manually.");
    }
  }

  function downloadTxtFile(text: string, filename: string) {
    if (!text.trim()) return;
    const blob = new Blob([text], { type: "text/plain;charset=utf-8" });
    const blobUrl = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = blobUrl;
    a.download = filename;
    a.click();
    URL.revokeObjectURL(blobUrl);
  }

  return (
    <div className="mx-auto w-full max-w-4xl">
      {/* Mode Switcher Tabs */}
      <div className="mb-4 flex justify-center">
        <div
          className="inline-flex w-full max-w-md rounded-2xl border border-white/10 bg-[#0d121d]/90 p-1.5 shadow-lg sm:w-auto"
          role="tablist"
          aria-label="SauraClip Tool Mode"
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "download"}
            onClick={() => {
              setActiveTab("download");
              setError(null);
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-all sm:flex-initial ${
              activeTab === "download"
                ? "bg-gradient-to-r from-amber-400 to-orange-500 text-slate-950 shadow-md"
                : "text-slate-300 hover:text-white"
            }`}
          >
            <Download className="h-4 w-4" />
            Download Video / Image
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "extract"}
            onClick={() => {
              setActiveTab("extract");
              setError(null);
            }}
            className={`flex flex-1 items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-sm font-semibold transition-all sm:flex-initial ${
              activeTab === "extract"
                ? "bg-gradient-to-r from-indigo-500 to-violet-500 text-white shadow-md"
                : "text-slate-300 hover:text-white"
            }`}
          >
            <FileText className="h-4 w-4" />
            Extract Text &amp; Speech
          </button>
        </div>
      </div>

      {/* Main Glass Workbench */}
      <div className="glass-panel rounded-3xl p-4 sm:p-6 shadow-[0_0_24px_2px_rgba(251,191,36,0.34),0_0_72px_10px_rgba(245,158,11,0.22)] transition-shadow duration-300">
        <form onSubmit={handleSubmit} className="space-y-4">
          {/* Input Bar */}
          <div className="relative flex flex-col gap-3 sm:flex-row sm:items-center">
            <div className="relative flex-1">
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder={placeholderText}
                aria-label="Video link URL"
                className="w-full rounded-2xl border border-white/15 bg-[#070a11]/90 py-4 pl-4 pr-28 text-sm text-white placeholder-slate-500 outline-none transition focus:border-amber-400/70 focus:ring-2 focus:ring-amber-400/20 sm:text-base"
              />

              <div className="absolute right-2.5 top-1/2 flex -translate-y-1/2 items-center gap-1.5">
                {detectedPlatform && (
                  <span
                    className={`hidden rounded-lg border px-2 py-0.5 text-[11px] font-semibold sm:inline-flex ${PLATFORM_META[detectedPlatform].badgeClass}`}
                  >
                    {PLATFORM_META[detectedPlatform].shortName}
                  </span>
                )}
                {url ? (
                  <button
                    type="button"
                    onClick={() => {
                      setUrl("");
                      setError(null);
                    }}
                    title="Clear link"
                    aria-label="Clear link"
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-white/10 hover:text-white"
                  >
                    <X className="h-4 w-4" />
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={handlePasteFromClipboard}
                    className="inline-flex items-center gap-1 rounded-xl border border-white/10 bg-white/5 px-2.5 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-white/10"
                  >
                    <ClipboardPaste className="h-3.5 w-3.5" />
                    Paste
                  </button>
                )}
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className={`inline-flex shrink-0 items-center justify-center gap-2 rounded-2xl px-6 py-3 text-sm font-bold transition-all disabled:cursor-not-allowed disabled:opacity-60 sm:text-base ${
                activeTab === "download"
                  ? "bg-gradient-to-r from-amber-400 via-amber-500 to-orange-500 text-slate-950 hover:brightness-110"
                  : "bg-gradient-to-r from-indigo-500 to-violet-500 text-white hover:brightness-110"
              }`}
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" />
                  {activeTab === "download" ? "Fetching..." : "Extracting..."}
                </>
              ) : activeTab === "download" ? (
                <>
                  <Download className="h-4 w-4" />
                  Get Media
                </>
              ) : (
                <>
                  <Sparkles className="h-4 w-4" />
                  Extract Text
                </>
              )}
            </button>
          </div>

          {/* Mobile detected platform pill */}
          {detectedPlatform && (
            <div className="flex items-center gap-2 sm:hidden">
              <span className="text-xs text-slate-400">Detected:</span>
              <span
                className={`rounded-lg border px-2 py-0.5 text-xs font-semibold ${PLATFORM_META[detectedPlatform].badgeClass}`}
              >
                {PLATFORM_META[detectedPlatform].name}
              </span>
            </div>
          )}

          {/* Extraction Controls */}
          {activeTab === "extract" && (
            <div className="grid gap-3 rounded-2xl border border-white/10 bg-[#090d16]/75 p-3.5 sm:grid-cols-12">
              <div className="sm:col-span-8">
                <label className="mb-2 block text-xs font-semibold uppercase tracking-wider text-slate-400">
                  Extraction Source
                </label>
                <div className="grid gap-2 sm:grid-cols-3">
                  {MODE_OPTIONS.map((opt) => {
                    const Icon = opt.icon;
                    const selected = extractMode === opt.value;
                    return (
                      <button
                        key={opt.value}
                        type="button"
                        onClick={() => setExtractMode(opt.value)}
                        className={`flex flex-col items-start rounded-xl border p-2.5 text-left transition ${
                          selected
                            ? "border-indigo-400/60 bg-indigo-500/15 text-white"
                            : "border-white/10 bg-white/[0.02] text-slate-300 hover:border-white/20"
                        }`}
                      >
                        <span className="flex items-center gap-1.5 text-xs font-semibold">
                          <Icon className="h-3.5 w-3.5 text-indigo-300" />
                          {opt.label}
                        </span>
                        <span className="mt-1 text-[11px] leading-snug text-slate-400">
                          {opt.hint}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="sm:col-span-4">
                <label
                  htmlFor="output-language"
                  className="mb-2 flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-slate-400"
                >
                  <Languages className="h-3.5 w-3.5 text-indigo-300" />
                  Output Language / Script
                </label>
                <select
                  id="output-language"
                  value={outputLanguage}
                  onChange={(e) => setOutputLanguage(e.target.value as OutputLanguage)}
                  className="w-full rounded-xl border border-white/15 bg-[#0e1422] px-3 py-2.5 text-sm text-white outline-none focus:border-indigo-400"
                >
                  {LANGUAGE_OPTIONS.map((lang) => (
                    <option key={lang.value} value={lang.value}>
                      {lang.label}
                    </option>
                  ))}
                </select>
                <p className="mt-1.5 text-[11px] text-slate-400">
                  Works with videos (up to 4 mins) &amp; image posts.
                </p>
              </div>
            </div>
          )}

          {/* Supported platform chips */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1 text-xs text-slate-400">
            <div className="flex flex-wrap items-center gap-2">
              <span>Supported:</span>
              {(["youtube", "instagram", "tiktok", "facebook", "twitter"] as Platform[]).map((p) => (
                <span
                  key={p}
                  className="inline-flex items-center gap-1.5 rounded-md border border-white/15 bg-white/[0.04] px-2 py-0.5 text-[11px] font-medium text-slate-300"
                >
                  <PlatformIcon platform={p} colored className="h-3 w-3 shrink-0" />
                  {PLATFORM_META[p].shortName}
                </span>
              ))}
            </div>
            <span className="text-[11px] text-slate-500">
              No login &bull; No watermark added
            </span>
          </div>
        </form>

        {/* Error Banner */}
        {error && (
          <div
            role="alert"
            className="mt-5 flex items-start gap-3 rounded-2xl border border-rose-500/30 bg-rose-500/10 p-4 text-sm text-rose-200"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-400" />
            <p>{error}</p>
          </div>
        )}

        {/* Download Results Card */}
        {activeTab === "download" && inspectData && (() => {
          const videoFormats = inspectData.formats.filter((f) => f.kind === "video");
          const audioFormats = inspectData.formats.filter((f) => f.kind === "audio");
          const imageItems = inspectData.images || [];
          const isImagePost =
            (inspectData.media_type === "image" || inspectData.media_type === "carousel") &&
            imageItems.length > 0;
          const safeSelectedIdx =
            imageItems.length > 0 ? Math.min(selectedImageIndex, imageItems.length - 1) : 0;
          const activeImage = imageItems[safeSelectedIdx];
          const durationLabel = formatDuration(inspectData.duration_seconds);

          return (
            <div className="mt-6 rounded-2xl border border-white/10 bg-[#090d16]/90 p-4 sm:p-5">
              <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
                {/* Left Column: Playable Video or Image/Carousel Preview + Metadata */}
                <div className="space-y-3 lg:col-span-5">
                  <div className="relative aspect-video w-full overflow-hidden rounded-xl border border-white/10 bg-black shadow-lg">
                    {isImagePost && activeImage ? (
                      <div className="relative h-full w-full bg-black">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          key={`${inspectData.url}-${activeImage.index}`}
                          src={`${DIRECT_BACKEND_URL}/api/preview?url=${encodeURIComponent(inspectData.url)}&index=${activeImage.index}`}
                          alt={`${inspectData.title} — ${activeImage.label}`}
                          className="h-full w-full object-contain"
                        />
                        {imageItems.length > 1 && (
                          <>
                            <button
                              type="button"
                              aria-label="Previous image"
                              onClick={() =>
                                setSelectedImageIndex(
                                  (safeSelectedIdx - 1 + imageItems.length) % imageItems.length
                                )
                              }
                              className="absolute left-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full border border-white/20 bg-black/65 text-white transition hover:bg-black/85"
                            >
                              <ChevronLeft className="h-4 w-4" />
                            </button>
                            <button
                              type="button"
                              aria-label="Next image"
                              onClick={() =>
                                setSelectedImageIndex((safeSelectedIdx + 1) % imageItems.length)
                              }
                              className="absolute right-2 top-1/2 flex h-8 w-8 -translate-y-1/2 items-center justify-center rounded-full border border-white/20 bg-black/65 text-white transition hover:bg-black/85"
                            >
                              <ChevronRight className="h-4 w-4" />
                            </button>
                            <span className="absolute bottom-2 right-2 rounded-md border border-white/15 bg-black/75 px-2 py-0.5 font-mono text-[11px] font-semibold text-white">
                              {safeSelectedIdx + 1} / {imageItems.length}
                            </span>
                          </>
                        )}
                      </div>
                    ) : inspectData.platform === "youtube" && inspectData.id ? (
                      <iframe
                        key={inspectData.id}
                        src={`https://www.youtube.com/embed/${encodeURIComponent(inspectData.id)}?rel=0`}
                        title={inspectData.title}
                        className="h-full w-full"
                        allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
                        allowFullScreen
                      />
                    ) : playingPreview ? (
                      <div className="relative h-full w-full bg-black">
                        <video
                          key={inspectData.url}
                          src={`${DIRECT_BACKEND_URL}/api/preview?url=${encodeURIComponent(inspectData.url)}`}
                          poster={inspectData.thumbnail || undefined}
                          controls
                          autoPlay
                          playsInline
                          onLoadStart={() => setPreviewBuffering(true)}
                          onCanPlay={() => setPreviewBuffering(false)}
                          onError={() => {
                            setPreviewBuffering(false);
                            setError(
                              "Inline video preview failed to load. You can still download the MP4 below."
                            );
                          }}
                          className="h-full w-full object-contain"
                        />
                        {previewBuffering && (
                          <div className="pointer-events-none absolute inset-0 flex items-center justify-center bg-black/45">
                            <Loader2 className="h-8 w-8 animate-spin text-white" />
                          </div>
                        )}
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => {
                          setError(null);
                          setPreviewBuffering(true);
                          setPlayingPreview(true);
                        }}
                        aria-label="Play video preview"
                        className="group relative h-full w-full text-left"
                      >
                        {inspectData.thumbnail ? (
                          /* eslint-disable-next-line @next/next/no-img-element */
                          <img
                            src={inspectData.thumbnail}
                            alt={inspectData.title}
                            referrerPolicy="no-referrer"
                            className="h-full w-full object-contain"
                          />
                        ) : (
                          <div className="flex h-full w-full items-center justify-center text-slate-500">
                            <Film className="h-8 w-8" />
                          </div>
                        )}
                        <span className="absolute inset-0 flex items-center justify-center bg-black/25 transition group-hover:bg-black/40">
                          <span className="flex h-12 w-12 items-center justify-center rounded-full bg-white/95 text-slate-950 shadow-lg transition group-hover:scale-105">
                            <Play className="ml-0.5 h-5 w-5 fill-current" />
                          </span>
                        </span>
                      </button>
                    )}
                  </div>

                  {isImagePost && imageItems.length > 1 && (
                    <div className="flex gap-2 overflow-x-auto pb-1">
                      {imageItems.map((img) => {
                        const isSelected = img.index === safeSelectedIdx;
                        return (
                          <button
                            key={img.index}
                            type="button"
                            onClick={() => setSelectedImageIndex(img.index)}
                            aria-label={`Select ${img.label}`}
                            className={`relative h-14 w-14 shrink-0 overflow-hidden rounded-lg border transition ${
                              isSelected
                                ? "border-amber-400 ring-2 ring-amber-400/30"
                                : "border-white/15 opacity-70 hover:opacity-100"
                            }`}
                          >
                            {/* eslint-disable-next-line @next/next/no-img-element */}
                            <img
                              src={`${DIRECT_BACKEND_URL}/api/preview?url=${encodeURIComponent(inspectData.url)}&index=${img.index}`}
                              alt={img.label}
                              className="h-full w-full object-cover"
                            />
                          </button>
                        );
                      })}
                    </div>
                  )}

                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span
                        className={`rounded-md border px-2 py-0.5 text-xs font-semibold ${PLATFORM_META[inspectData.platform].badgeClass}`}
                      >
                        {PLATFORM_META[inspectData.platform].shortName}
                      </span>
                      {isImagePost && (
                        <span className="inline-flex items-center gap-1 rounded-md border border-amber-400/30 bg-amber-500/10 px-2 py-0.5 text-xs font-medium text-amber-300">
                          <ImageIcon className="h-3 w-3" />
                          {imageItems.length > 1
                            ? `Carousel · ${imageItems.length} Photos`
                            : "Image Post"}
                        </span>
                      )}
                      {inspectData.is_short_form && (
                        <span className="rounded-md border border-indigo-400/30 bg-indigo-500/10 px-2 py-0.5 text-xs font-medium text-indigo-300">
                          Short-form
                        </span>
                      )}
                      {durationLabel && (
                        <span className="inline-flex items-center gap-1 rounded-md border border-emerald-400/30 bg-emerald-500/15 px-2 py-0.5 font-mono text-xs font-semibold text-emerald-300">
                          <Clock className="h-3 w-3" />
                          {durationLabel}
                        </span>
                      )}
                    </div>

                    <h3 className="line-clamp-2 text-base font-bold leading-snug text-white">
                      {inspectData.title}
                    </h3>

                    {inspectData.author && (
                      <p className="text-xs text-slate-400">Creator: {inspectData.author}</p>
                    )}

                    {(inspectData.is_short_form || isImagePost) && (
                      <button
                        type="button"
                        onClick={() => setActiveTab("extract")}
                        className="inline-flex items-center gap-1.5 pt-1 text-xs font-semibold text-indigo-300 hover:text-indigo-200"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        {isImagePost
                          ? "Extract text / quotes from this post →"
                          : "Extract text / speech from this clip →"}
                      </button>
                    )}
                  </div>
                </div>

                {/* Right Column: Clean Quality & Size Table */}
                <div className="space-y-4 lg:col-span-7">
                  {isImagePost && (
                    <div className="overflow-hidden rounded-xl border border-white/10 bg-[#0d1320]/90">
                      <div className="flex items-center justify-between border-b border-white/10 bg-white/[0.02] px-4 py-2.5">
                        <div className="flex items-center gap-2 text-sm font-semibold text-white">
                          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-amber-500/20 text-amber-300">
                            <ImageIcon className="h-3.5 w-3.5" />
                          </span>
                          {imageItems.length > 1 ? `Images (${imageItems.length})` : "Image"}
                        </div>
                        <span className="text-[11px] text-slate-400">Original Quality</span>
                      </div>

                      <div className="divide-y divide-white/5">
                        {imageItems.length > 1 && (() => {
                          const isZipBusy = downloadingPreset === "images_zip";
                          const isOtherBusy =
                            downloadingPreset !== null && downloadingPreset !== "images_zip";
                          return (
                            <div className="flex items-center justify-between gap-3 bg-amber-500/[0.06] px-4 py-3">
                              <div className="flex min-w-0 items-center gap-2.5">
                                <span className="inline-flex shrink-0 items-center gap-1 rounded-md bg-amber-400 px-2 py-0.5 text-[11px] font-bold uppercase text-slate-950">
                                  <Archive className="h-3 w-3" />
                                  ZIP
                                </span>
                                <span className="text-sm font-semibold text-white">
                                  Download All Photos ({imageItems.length})
                                </span>
                              </div>
                              <button
                                type="button"
                                disabled={isZipBusy || isOtherBusy}
                                onClick={() => triggerDownload("images_zip", "zip")}
                                className="inline-flex min-w-[6.75rem] items-center justify-center gap-1.5 rounded-lg border border-amber-400/60 bg-amber-400/15 px-3 py-1.5 text-xs font-semibold text-amber-200 transition hover:bg-amber-400 hover:text-slate-950 disabled:cursor-not-allowed disabled:opacity-50"
                              >
                                {isZipBusy ? (
                                  <>
                                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                    Zipping...
                                  </>
                                ) : (
                                  <>
                                    <Download className="h-3.5 w-3.5" />
                                    Download All
                                  </>
                                )}
                              </button>
                            </div>
                          );
                        })()}

                        {imageItems.map((img) => {
                          const busyKey = `image:${img.index}`;
                          const isBusy = downloadingPreset === busyKey;
                          const isOtherBusy =
                            downloadingPreset !== null && downloadingPreset !== busyKey;
                          const isActive = img.index === safeSelectedIdx;
                          return (
                            <div
                              key={img.index}
                              onClick={() => setSelectedImageIndex(img.index)}
                              className={`flex cursor-pointer items-center justify-between gap-3 px-4 py-2.5 transition ${
                                isActive ? "bg-white/[0.04]" : "hover:bg-white/[0.03]"
                              }`}
                            >
                              <div className="flex min-w-0 items-center gap-2.5">
                                <span className="shrink-0 rounded-md bg-amber-400 px-2 py-0.5 text-[11px] font-bold uppercase text-slate-950">
                                  {img.ext}
                                </span>
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="text-sm font-semibold text-white">
                                    {img.label}
                                  </span>
                                  {img.width && img.height && (
                                    <span className="rounded border border-white/10 bg-white/5 px-1.5 py-0.5 font-mono text-[10px] font-medium text-slate-300">
                                      {img.width}&times;{img.height}
                                    </span>
                                  )}
                                </div>
                              </div>

                              <div className="flex shrink-0 items-center gap-4">
                                <span className="min-w-[4.5rem] text-right font-mono text-xs font-medium tabular-nums text-slate-300 sm:text-sm">
                                  {img.filesize_mb ? `${img.filesize_mb} MB` : "—"}
                                </span>

                                <button
                                  type="button"
                                  disabled={isBusy || isOtherBusy}
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    triggerDownload("image", img.ext, img.index);
                                  }}
                                  className="inline-flex min-w-[6.75rem] items-center justify-center gap-1.5 rounded-lg border border-emerald-400/50 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500 hover:text-slate-950 disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                  {isBusy ? (
                                    <>
                                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                      Saving...
                                    </>
                                  ) : (
                                    <>
                                      <Download className="h-3.5 w-3.5" />
                                      Download
                                      <Zap className="h-3 w-3 opacity-80" />
                                    </>
                                  )}
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {videoFormats.length > 0 && (
                    <div className="overflow-hidden rounded-xl border border-white/10 bg-[#0d1320]/90">
                      <div className="flex items-center justify-between border-b border-white/10 bg-white/[0.02] px-4 py-2.5">
                        <div className="flex items-center gap-2 text-sm font-semibold text-white">
                          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-emerald-500/20 text-emerald-400">
                            <Video className="h-3.5 w-3.5" />
                          </span>
                          Video
                        </div>
                        <span className="text-[11px] text-slate-400">MP4 with audio</span>
                      </div>

                      <div className="divide-y divide-white/5">
                        {videoFormats.map((fmt) => {
                          const isBusy = downloadingPreset === fmt.format_id;
                          const isOtherBusy =
                            downloadingPreset !== null && downloadingPreset !== fmt.format_id;
                          const isBest = fmt.format_id === "best";
                          return (
                            <div
                              key={fmt.format_id}
                              className="flex items-center justify-between gap-3 px-4 py-2.5 transition hover:bg-white/[0.03]"
                            >
                              <div className="flex min-w-0 items-center gap-2.5">
                                <span className="shrink-0 rounded-md bg-amber-400 px-2 py-0.5 text-[11px] font-bold uppercase text-slate-950">
                                  {fmt.ext}
                                </span>
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="text-sm font-semibold text-white">
                                    {fmt.resolution || fmt.label}
                                  </span>
                                  {isBest && (
                                    <span className="rounded border border-amber-400/30 bg-amber-500/10 px-1.5 py-0.5 text-[10px] font-semibold text-amber-300">
                                      Best
                                    </span>
                                  )}
                                  {fmt.fps && fmt.fps >= 50 && (
                                    <span className="rounded border border-white/10 bg-white/5 px-1.5 py-0.5 text-[10px] font-medium text-slate-300">
                                      {fmt.fps}fps
                                    </span>
                                  )}
                                </div>
                              </div>

                              <div className="flex shrink-0 items-center gap-4">
                                <span className="min-w-[4.5rem] text-right font-mono text-xs font-medium tabular-nums text-slate-300 sm:text-sm">
                                  {fmt.filesize_mb ? `${fmt.filesize_mb} MB` : "—"}
                                </span>

                                <button
                                  type="button"
                                  disabled={isBusy || isOtherBusy}
                                  onClick={() => triggerDownload(fmt.format_id, fmt.ext)}
                                  className="inline-flex min-w-[6.75rem] items-center justify-center gap-1.5 rounded-lg border border-emerald-400/50 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500 hover:text-slate-950 disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                  {isBusy ? (
                                    <>
                                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                      Saving...
                                    </>
                                  ) : (
                                    <>
                                      <Download className="h-3.5 w-3.5" />
                                      Download
                                      <Zap className="h-3 w-3 opacity-80" />
                                    </>
                                  )}
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}

                  {audioFormats.length > 0 && (
                    <div className="overflow-hidden rounded-xl border border-white/10 bg-[#0d1320]/90">
                      <div className="flex items-center justify-between border-b border-white/10 bg-white/[0.02] px-4 py-2.5">
                        <div className="flex items-center gap-2 text-sm font-semibold text-white">
                          <span className="flex h-6 w-6 items-center justify-center rounded-md bg-emerald-500/20 text-emerald-400">
                            <Music className="h-3.5 w-3.5" />
                          </span>
                          Audio
                        </div>
                        <span className="text-[11px] text-slate-400">MP3 &amp; Original</span>
                      </div>

                      <div className="divide-y divide-white/5">
                        {audioFormats.map((fmt) => {
                          const isBusy = downloadingPreset === fmt.format_id;
                          const isOtherBusy =
                            downloadingPreset !== null && downloadingPreset !== fmt.format_id;
                          return (
                            <div
                              key={fmt.format_id}
                              className="flex items-center justify-between gap-3 px-4 py-2.5 transition hover:bg-white/[0.03]"
                            >
                              <div className="flex min-w-0 items-center gap-2.5">
                                <span className="shrink-0 rounded-md bg-emerald-400 px-2 py-0.5 text-[11px] font-bold uppercase text-slate-950">
                                  {fmt.ext}
                                </span>
                                <span className="text-sm font-semibold text-white">
                                  {fmt.resolution || fmt.label}
                                </span>
                              </div>

                              <div className="flex shrink-0 items-center gap-4">
                                <span className="min-w-[4.5rem] text-right font-mono text-xs font-medium tabular-nums text-slate-300 sm:text-sm">
                                  {fmt.filesize_mb ? `${fmt.filesize_mb} MB` : "—"}
                                </span>

                                <button
                                  type="button"
                                  disabled={isBusy || isOtherBusy}
                                  onClick={() => triggerDownload(fmt.format_id, fmt.ext)}
                                  className="inline-flex min-w-[6.75rem] items-center justify-center gap-1.5 rounded-lg border border-emerald-400/50 bg-emerald-500/10 px-3 py-1.5 text-xs font-semibold text-emerald-300 transition hover:bg-emerald-500 hover:text-slate-950 disabled:cursor-not-allowed disabled:opacity-50"
                                >
                                  {isBusy ? (
                                    <>
                                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                      Saving...
                                    </>
                                  ) : (
                                    <>
                                      <Download className="h-3.5 w-3.5" />
                                      Download
                                    </>
                                  )}
                                </button>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              </div>
            </div>
          );
        })()}

        {/* Text Extraction Results Card */}
        {activeTab === "extract" && extractData && (
          <div className="mt-6 space-y-4 rounded-2xl border border-white/10 bg-[#090d16]/90 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-white/10 pb-3">
              <div className="space-y-1">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-md border px-2 py-0.5 text-xs font-semibold ${PLATFORM_META[extractData.platform].badgeClass}`}
                  >
                    {PLATFORM_META[extractData.platform].shortName}
                  </span>
                  <span className="rounded-md border border-indigo-400/30 bg-indigo-500/15 px-2 py-0.5 text-xs font-medium text-indigo-200">
                    {extractData.extraction_method}
                  </span>
                  <span className="rounded-md border border-white/10 bg-white/5 px-2 py-0.5 text-xs text-slate-300">
                    Language: {extractData.detected_language}
                  </span>
                </div>
                <h3 className="text-sm font-semibold text-slate-200 line-clamp-1">
                  {extractData.title}
                </h3>
              </div>

              <div className="text-right font-mono text-[11px] text-slate-400">
                <div>Engine: {extractData.engine}</div>
                {extractData.frames_analyzed > 0 && (
                  <div>
                    {extractData.frames_analyzed}{" "}
                    {extractData.extraction_method.includes("Image")
                      ? extractData.frames_analyzed === 1
                        ? "image inspected"
                        : "images inspected"
                      : "keyframes inspected"}
                  </div>
                )}
              </div>
            </div>

            {extractData.warnings.length > 0 && (
              <div className="space-y-1 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
                {extractData.warnings.map((w, i) => (
                  <p key={i}>{w}</p>
                ))}
              </div>
            )}

            {/* Two Separate Extraction Boxes: Written Text & Spoken Voice */}
            <div ref={extractResultRef} className="scroll-mt-20 space-y-4">
              {[
                {
                  key: "visual" as const,
                  show: lastExtractMode !== "audio" || Boolean(visualText.trim()),
                  title: "Written Text (In Video)",
                  badge: "On-Screen OCR",
                  badgeClass: "border-amber-400/30 bg-amber-500/10 text-amber-200",
                  icon: Eye,
                  value: visualText,
                  onChange: setVisualText,
                  isRtl: isVisualRtl,
                  filename: "sauraclip-written-text.txt",
                  emptyMessage: "No written text was detected on screen in this video.",
                  placeholder: "On-screen text will appear here...",
                },
                {
                  key: "audio" as const,
                  show: lastExtractMode !== "visual" || Boolean(audioText.trim()),
                  title: "Spoken Voice (Speech-to-Text)",
                  badge: "Voice Only · Songs Excluded",
                  badgeClass: "border-indigo-400/30 bg-indigo-500/15 text-indigo-200",
                  icon: AudioLines,
                  value: audioText,
                  onChange: setAudioText,
                  isRtl: isAudioRtl,
                  filename: "sauraclip-spoken-voice.txt",
                  emptyMessage:
                    extractData.audio_note || "No spoken voice detected in this video.",
                  placeholder: "Spoken voice transcript will appear here...",
                },
              ]
                .filter((box) => box.show)
                .map((box) => {
                  const BoxIcon = box.icon;
                  const hasContent = Boolean(box.value.trim());
                  return (
                    <div
                      key={box.key}
                      className="space-y-3 rounded-2xl border border-white/10 bg-[#060911]/90 p-3.5 sm:p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <BoxIcon className="h-4 w-4 text-slate-300" />
                          <span className="text-sm font-semibold text-white">
                            {box.title}
                          </span>
                          <span
                            className={`rounded-md border px-2 py-0.5 text-[11px] font-medium ${box.badgeClass}`}
                          >
                            {box.badge}
                          </span>
                        </div>
                        {hasContent && (
                          <span className="font-mono text-xs text-slate-400">
                            {box.value.length} chars
                          </span>
                        )}
                      </div>

                      {hasContent ? (
                        <>
                          <textarea
                            rows={box.value.length > 400 ? 8 : 5}
                            value={box.value}
                            onChange={(e) => box.onChange(e.target.value)}
                            dir={box.isRtl ? "rtl" : "ltr"}
                            placeholder={box.placeholder}
                            className={`w-full rounded-xl border border-white/15 bg-[#090d16] p-3.5 text-base leading-relaxed text-white outline-none transition focus:border-indigo-400 ${
                              box.isRtl ? "rtl-text" : ""
                            }`}
                          />

                          <div className="flex flex-wrap items-center gap-2.5">
                            <button
                              type="button"
                              onClick={() => copyBoxText(box.key, box.value)}
                              className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/10 px-4 py-2 text-sm font-semibold text-white transition hover:bg-white/15"
                            >
                              {copiedBox === box.key ? (
                                <>
                                  <Check className="h-4 w-4 text-emerald-400" />
                                  Copied!
                                </>
                              ) : (
                                <>
                                  <Copy className="h-4 w-4" />
                                  Copy Text
                                </>
                              )}
                            </button>

                            <button
                              type="button"
                              onClick={() => downloadTxtFile(box.value, box.filename)}
                              className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-3.5 py-2 text-sm font-medium text-slate-200 transition hover:bg-white/10"
                            >
                              <FileDown className="h-4 w-4" />
                              Save .txt
                            </button>

                            <a
                              href={buildXIntentUrl(box.value)}
                              target="_blank"
                              rel="noopener noreferrer"
                              className="ml-auto inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2 text-sm font-bold text-slate-950 transition hover:bg-slate-200"
                            >
                              <Share2 className="h-4 w-4" />
                              Share Directly to X
                              <ExternalLink className="h-3.5 w-3.5" />
                            </a>
                          </div>
                        </>
                      ) : (
                        <p className="rounded-xl border border-dashed border-white/10 bg-white/[0.02] px-3.5 py-2.5 text-xs text-slate-400">
                          {box.emptyMessage}
                        </p>
                      )}
                    </div>
                  );
                })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
