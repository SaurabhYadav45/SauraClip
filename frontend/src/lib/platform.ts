import type { Platform } from "./types";

export const PLATFORM_META: Record<
  Platform,
  {
    name: string;
    shortName: string;
    badgeClass: string;
    placeholder: string;
  }
> = {
  youtube: {
    name: "YouTube & Shorts",
    shortName: "YouTube",
    badgeClass: "bg-red-500/15 text-red-300 border-red-500/30",
    placeholder: "https://www.youtube.com/shorts/...",
  },
  instagram: {
    name: "Instagram Reels & Posts",
    shortName: "Instagram",
    badgeClass: "bg-pink-500/15 text-pink-300 border-pink-500/30",
    placeholder: "https://www.instagram.com/p/... or /reel/...",
  },
  tiktok: {
    name: "TikTok Videos & Photos",
    shortName: "TikTok",
    badgeClass: "bg-cyan-500/15 text-cyan-300 border-cyan-500/30",
    placeholder: "https://www.tiktok.com/@username/video/...",
  },
  facebook: {
    name: "Facebook & Watch",
    shortName: "Facebook",
    badgeClass: "bg-blue-500/15 text-blue-300 border-blue-500/30",
    placeholder: "https://www.facebook.com/reel/...",
  },
  twitter: {
    name: "X (Twitter)",
    shortName: "X / Twitter",
    badgeClass: "bg-slate-400/15 text-slate-200 border-slate-400/30",
    placeholder: "https://x.com/user/status/...",
  },
};

export function detectPlatformFromUrl(input: string): Platform | null {
  const value = input.trim().toLowerCase();
  if (!value) return null;
  if (value.includes("youtube.com") || value.includes("youtu.be")) return "youtube";
  if (value.includes("instagram.com") || value.includes("instagr.am")) return "instagram";
  if (value.includes("tiktok.com") || value.includes("tiktokv.com")) return "tiktok";
  if (value.includes("facebook.com") || value.includes("fb.watch") || value.includes("fb.com")) {
    return "facebook";
  }
  if (value.includes("twitter.com") || value.includes("x.com")) return "twitter";
  return null;
}

export function formatDuration(seconds?: number | null): string {
  if (!seconds || seconds <= 0) return "";
  const total = Math.round(seconds);
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${secs.toString().padStart(2, "0")}`;
}

export function buildXIntentUrl(text: string): string {
  const trimmed = text.trim();
  return `https://x.com/intent/tweet?text=${encodeURIComponent(trimmed)}`;
}

export function isLikelyRtl(text: string): boolean {
  return /[\u0600-\u06FF\u0750-\u077F]/.test(text);
}
