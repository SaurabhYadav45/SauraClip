import type { Platform } from "./types";

export interface SeoFaq {
  question: string;
  answer: string;
}

export interface SeoPageConfig {
  slug: string;
  title: string;
  metaTitle: string;
  metaDescription: string;
  keywords: string[];
  badge: string;
  headline: string;
  highlight: string;
  subheadline: string;
  defaultTab: "download" | "extract";
  focusPlatform?: Platform;
  steps: { title: string; description: string }[];
  faqs: SeoFaq[];
}

export const SEO_PAGES: Record<string, SeoPageConfig> = {
  home: {
    slug: "/",
    title: "SauraClip",
    metaTitle: "SauraClip — Download Videos, Extract Text & Transcribe Speech",
    metaDescription:
      "Turn any social media video into something more. Download videos, extract audio, transcribe spoken words, and capture on-screen text, Shayari, and quotes from YouTube, Instagram, TikTok, Facebook, and X.",
    keywords: [
      "youtube video downloader",
      "instagram reels downloader",
      "tiktok video downloader",
      "facebook video downloader",
      "twitter x video downloader",
      "video text extractor",
      "extract text from video",
      "speech to text video",
      "video to text hindi urdu",
    ],
    badge: "Free Tools · No Login Required · AI-Powered Text Extraction",
    headline: "A Video Is More Than Just a Video.",
    highlight: "Download. Extract. Transcribe.",
    subheadline:
      "Turn any social video into something more. Download HD clips and audio, transcribe speech, and capture on-screen text or quotes from YouTube, Instagram, TikTok, Facebook, and X.",
    defaultTab: "download",
    steps: [
      {
        title: "Paste any video or Reel link",
        description:
          "Drop a link from YouTube Shorts, Instagram Reels, TikTok, Facebook Watch, or X. SauraClip auto-detects the platform immediately.",
      },
      {
        title: "Download HD or Extract Text",
        description:
          "Pick 1080p/720p MP4 or MP3 audio to save offline, or switch to Extract Text to capture on-screen captions, quotes, and spoken words.",
      },
      {
        title: "Copy or Share Directly to X",
        description:
          "Edit the extracted Hindi, Urdu, Hinglish, or English text, copy it with one tap, or launch a pre-filled X post.",
      },
    ],
    faqs: [
      {
        question: "Is SauraClip completely free with no login or signup?",
        answer:
          "Yes. You never need an account, email, or extension. Paste a public video link and download or extract text immediately.",
      },
      {
        question: "How does it extract on-screen text when a video only has background music?",
        answer:
          "SauraClip samples key visual frames from the clip and runs multimodal Vision/OCR extraction to read on-screen text, quotes, and poetry while ignoring background music and watermarks.",
      },
      {
        question: "What if someone is speaking or doing a voiceover in the video?",
        answer:
          "Audio mode isolates the voice track and transcribes spoken Hindi, Urdu, Hinglish, English, and other languages accurately—even over light background music.",
      },
      {
        question: "Which platforms and formats are supported?",
        answer:
          "YouTube (videos & Shorts), Instagram (Reels & video posts), TikTok (videos & short links), Facebook (Watch & Reels), and X/Twitter videos are supported in MP4 (up to 1080p) and MP3 audio.",
      },
    ],
  },
  youtube: {
    slug: "/youtube-video-downloader",
    title: "YouTube & Shorts Downloader",
    metaTitle: "Free YouTube & Shorts Downloader (1080p MP4 & MP3) — SauraClip",
    metaDescription:
      "Download YouTube videos and YouTube Shorts in 1080p, 720p MP4 or MP3 audio for free without login. Also extract text from Shorts in one click.",
    keywords: [
      "youtube video downloader",
      "youtube shorts downloader",
      "youtube to mp3",
      "download youtube 1080p",
    ],
    badge: "YouTube & Shorts • Up to 1080p MP4 + MP3",
    headline: "YouTube & Shorts Downloader",
    highlight: "Fast 1080p MP4 & MP3.",
    subheadline:
      "Save YouTube videos and Shorts cleanly with merged audio, or switch tabs to transcribe spoken insights and on-screen captions.",
    defaultTab: "download",
    focusPlatform: "youtube",
    steps: [
      {
        title: "Copy the YouTube or Shorts URL",
        description: "Supports youtube.com/watch, youtube.com/shorts, and youtu.be links.",
      },
      {
        title: "Inspect Available Qualities",
        description: "Choose 1080p Full HD, 720p HD, 480p, or MP3 audio.",
      },
      {
        title: "Save Instantly",
        description: "Merged MP4 streams directly to your device with zero popups.",
      },
    ],
    faqs: [
      {
        question: "Does 1080p YouTube download include audio?",
        answer:
          "Yes. SauraClip automatically merges high-resolution video and audio streams into a single playable MP4 file.",
      },
      {
        question: "Can I extract text from YouTube Shorts?",
        answer:
          "Yes! Switch to the Extract Text tab to pull either on-screen text or spoken narration from any public YouTube Short.",
      },
    ],
  },
  instagram: {
    slug: "/instagram-reels-downloader",
    title: "Instagram Reels Downloader",
    metaTitle: "Free Instagram Reels Downloader & Text Extractor — SauraClip",
    metaDescription:
      "Download Instagram Reels in HD MP4 with audio or extract on-screen text, quotes, and speech in Hindi, Urdu & English without login.",
    keywords: [
      "instagram reels downloader",
      "download ig reels hd",
      "instagram reel text extractor",
      "instagram quote text copy",
    ],
    badge: "Instagram Reels • HD Video + Text Extractor",
    headline: "Instagram Reels Downloader",
    highlight: "Save Reels or Extract Text.",
    subheadline:
      "Download public Instagram Reels in crisp MP4, or extract on-screen text, quotes, and spoken audio to copy or share on X.",
    defaultTab: "download",
    focusPlatform: "instagram",
    steps: [
      {
        title: "Copy Reel Link from Instagram",
        description: "Tap Share -> Copy Link on any public Instagram Reel or video post.",
      },
      {
        title: "Download or Extract Text",
        description: "Download the Reel MP4/MP3 or extract the text and speech from the video.",
      },
      {
        title: "Copy or Share to X",
        description: "Post the extracted lines straight to X with one click.",
      },
    ],
    faqs: [
      {
        question: "Do I need to log into Instagram?",
        answer:
          "No login is required for public Reels. Private account posts cannot be accessed.",
      },
      {
        question: "Can it read Urdu and Hindi text on Reels?",
        answer:
          "Yes, you can pick Auto-detect, Hindi (Devanagari), Urdu, Hinglish, or English output.",
      },
    ],
  },
  tiktok: {
    slug: "/tiktok-video-downloader",
    title: "TikTok Video Downloader",
    metaTitle: "Free TikTok Video Downloader (No Watermark HD MP4 & MP3) — SauraClip",
    metaDescription:
      "Download TikTok videos without watermark in HD MP4 or MP3 audio for free with no login. Supports tiktok.com, vm.tiktok.com, and vt.tiktok.com links.",
    keywords: [
      "tiktok video downloader",
      "download tiktok without watermark",
      "tiktok to mp4",
      "tiktok to mp3",
      "tiktok text extractor",
    ],
    badge: "TikTok • Watermark-Free HD MP4 & MP3",
    headline: "TikTok Video Downloader",
    highlight: "No Watermark HD MP4 & MP3.",
    subheadline:
      "Paste any public tiktok.com, vm.tiktok.com, or vt.tiktok.com link to save clean MP4 videos without watermarks, extract MP3 audio, or pull on-screen text and speech.",
    defaultTab: "download",
    focusPlatform: "tiktok",
    steps: [
      {
        title: "Copy the TikTok Video Link",
        description:
          "Tap Share -> Copy Link on any public TikTok video. Supports full and short vm/vt.tiktok.com links.",
      },
      {
        title: "Pick HD MP4 or MP3 Audio",
        description:
          "SauraClip automatically prioritizes clean, non-watermarked MP4 streams alongside MP3 audio.",
      },
      {
        title: "Download or Extract Text",
        description:
          "Save directly to your device or switch to Extract Text to capture captions and spoken quotes.",
      },
    ],
    faqs: [
      {
        question: "Does SauraClip download TikTok videos without watermark?",
        answer:
          "Yes. When a clean playback stream is available from TikTok, SauraClip automatically selects the watermark-free MP4 stream over watermarked downloads.",
      },
      {
        question: "Do short TikTok share links (vm.tiktok.com / vt.tiktok.com) work?",
        answer:
          "Yes. Both full tiktok.com/@user/video/... URLs and mobile share links like vm.tiktok.com and vt.tiktok.com are supported.",
      },
    ],
  },
  facebook: {
    slug: "/facebook-video-downloader",
    title: "Facebook Video Downloader",
    metaTitle: "Free Facebook Video & Reels Downloader (HD MP4) — SauraClip",
    metaDescription:
      "Download public Facebook videos, Watch clips, and FB Reels in HD MP4 or MP3 audio without signup or extensions.",
    keywords: [
      "facebook video downloader",
      "fb watch downloader",
      "download facebook reels",
    ],
    badge: "Facebook & Watch • HD MP4 & Audio",
    headline: "Facebook Video Downloader",
    highlight: "Watch & Reels in HD.",
    subheadline:
      "Paste any public facebook.com or fb.watch link to save videos in MP4 or extract audio cleanly on mobile and desktop.",
    defaultTab: "download",
    focusPlatform: "facebook",
    steps: [
      {
        title: "Copy Public Facebook Video Link",
        description: "Supports facebook.com/watch, facebook.com/reel, and fb.watch URLs.",
      },
      {
        title: "Select MP4 Quality or MP3",
        description: "Pick HD or compact mobile resolution.",
      },
      {
        title: "Download Cleanly",
        description: "Direct browser download with no watermarks added.",
      },
    ],
    faqs: [
      {
        question: "Does it work on mobile browsers?",
        answer:
          "Yes, SauraClip is fully responsive and works in Chrome, Safari, and Edge on Android, iOS, and desktop.",
      },
    ],
  },
  twitter: {
    slug: "/twitter-video-downloader",
    title: "Twitter / X Video Downloader",
    metaTitle: "Free X (Twitter) Video & GIF Downloader — SauraClip",
    metaDescription:
      "Download X (Twitter) videos in HD MP4 or MP3 audio for free without login. Works on x.com and twitter.com links.",
    keywords: [
      "twitter video downloader",
      "x video downloader",
      "download x videos mp4",
    ],
    badge: "X (Twitter) • Direct MP4 & MP3",
    headline: "X (Twitter) Video Downloader",
    highlight: "Save X Clips in Seconds.",
    subheadline:
      "Paste any x.com or twitter.com post URL to download embedded videos in high quality or extract spoken clips as text.",
    defaultTab: "download",
    focusPlatform: "twitter",
    steps: [
      {
        title: "Copy the X Post Link",
        description: "Works with both x.com and twitter.com status URLs.",
      },
      {
        title: "Pick Your Resolution",
        description: "Choose Best MP4, 720p, 480p, or MP3 audio.",
      },
      {
        title: "Save to Your Device",
        description: "Fast, free, and no signup needed.",
      },
    ],
    faqs: [
      {
        question: "Can I extract spoken quotes from X videos?",
        answer:
          "Yes—switch to the Extract Text tab to transcribe speech from short X clips.",
      },
    ],
  },
  shayari: {
    slug: "/reels-shayari-text-extractor",
    title: "Video & Reels Text Extractor",
    metaTitle: "Extract On-Screen Text & Speech from Videos — SauraClip",
    metaDescription:
      "Extract on-screen text, quotes, and Shayari or transcribe spoken speech from Instagram Reels, TikTok, and YouTube Shorts in Hindi, Urdu, Hinglish & English, then copy or share directly to X.",
    keywords: [
      "video text extractor",
      "extract text from youtube shorts",
      "instagram reel ocr text",
      "speech to text reels hindi urdu",
      "share video quote to twitter x",
    ],
    badge: "AI Vision OCR + Speech-to-Text • Hindi / Urdu / English",
    headline: "Extract Text & Speech",
    highlight: "Copy or Post to X in One Click.",
    subheadline:
      "Whether a video has on-screen quotes, captions, or Shayari over music, or someone speaking a voiceover, SauraClip extracts clean text in the right language to edit, copy, or share directly to X.",
    defaultTab: "extract",
    steps: [
      {
        title: "Paste a Short or Reel Link",
        description: "Works great with Instagram Reels, YouTube Shorts, TikTok, and short X/FB clips.",
      },
      {
        title: "Auto-Detect Visual or Spoken Text",
        description:
          "Choose Auto (Smart), On-Screen Text (for quotes, captions & poetry over music), or Spoken Audio (for speeches & voiceovers).",
      },
      {
        title: "Copy or Post to X",
        description:
          "Fine-tune the text, copy it, save as .txt, or open a pre-filled X post.",
      },
    ],
    faqs: [
      {
        question: "How does it handle videos that only play music with text on screen?",
        answer:
          "SauraClip extracts distinct keyframes across the clip and reads the overlaid text in sequence while filtering out @usernames and duplicate lines.",
      },
      {
        question: "Can it extract Hinglish vs Devanagari Hindi or Urdu?",
        answer:
          "Yes. Use the Output Language selector to keep the exact original script or convert cleanly into Hindi (Devanagari), Urdu (Nastaliq), Hinglish, or English.",
      },
      {
        question: "Can I edit and export long extracted text?",
        answer:
          "Yes. You can edit the full extracted text directly in the editor, copy it in one click, or save it as a .txt file.",
      },
    ],
  },
};
