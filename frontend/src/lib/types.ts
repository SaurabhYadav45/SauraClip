export type Platform = "youtube" | "instagram" | "tiktok" | "facebook" | "twitter";

export type ExtractMode = "auto" | "visual" | "audio";

export type OutputLanguage =
  | "auto"
  | "hi"
  | "ur"
  | "hinglish"
  | "en"
  | "pa"
  | "ar"
  | "es";

export type MediaType = "video" | "image" | "carousel";

export interface MediaFormat {
  format_id: string;
  label: string;
  ext: string;
  kind: "video" | "audio";
  resolution?: string | null;
  fps?: number | null;
  filesize_mb?: number | null;
  has_audio: boolean;
}

export interface ImageMediaItem {
  index: number;
  url: string;
  label: string;
  ext: string;
  width?: number | null;
  height?: number | null;
  filesize_mb?: number | null;
}

export interface InspectResponse {
  platform: Platform;
  url: string;
  id: string;
  title: string;
  author?: string | null;
  duration_seconds?: number | null;
  thumbnail?: string | null;
  is_short_form: boolean;
  media_type?: MediaType;
  images?: ImageMediaItem[];
  formats: MediaFormat[];
}

export interface ExtractTextResponse {
  platform: Platform;
  title: string;
  detected_language: string;
  extraction_method: string;
  engine: string;
  text: string;
  visual_text?: string | null;
  audio_text?: string | null;
  audio_note?: string | null;
  duration_seconds?: number | null;
  frames_analyzed: number;
  x_share_url: string;
  warnings: string[];
}

export interface CapabilitiesResponse {
  yt_dlp_ready: boolean;
  ffmpeg_ready: boolean;
  engines: Record<string, boolean>;
  supported_platforms: Platform[];
  max_extract_duration_seconds: number;
}
