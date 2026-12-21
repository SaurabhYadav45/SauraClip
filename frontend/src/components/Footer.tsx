import Image from "next/image";
import Link from "next/link";
import { AudioLines, FileText, Languages } from "lucide-react";
import {
  FacebookIcon,
  InstagramIcon,
  TikTokIcon,
  XIcon,
  YouTubeIcon,
} from "./PlatformIcons";

export function Footer() {
  return (
    <footer className="mt-20 border-t border-white/10 bg-[#05070b]/80">
      <div className="mx-auto max-w-6xl px-4 py-12 sm:px-6">
        <div className="grid gap-8 sm:grid-cols-2 lg:grid-cols-4">
          <div>
            <Link href="/" className="inline-flex items-center gap-2">
              <Image
                src="/sauraclip-logo.png"
                alt="SauraClip logo"
                width={28}
                height={28}
                className="h-7 w-7 object-contain drop-shadow-[0_2px_8px_rgba(249,115,22,0.25)]"
              />
              <span className="text-lg font-extrabold tracking-tight leading-none">
                <span className="text-white">Saura</span>
                <span className="bg-gradient-to-b from-amber-300 via-amber-500 to-orange-600 bg-clip-text text-transparent">
                  Clip
                </span>
              </span>
            </Link>
            <p className="mt-2 text-sm leading-relaxed text-slate-400">
              Free, login-free social media downloader and AI text &amp; speech
              extractor built for speed across every device.
            </p>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Video Downloaders
            </h4>
            <ul className="mt-3 space-y-2.5 text-sm text-slate-300">
              <li>
                <Link
                  href="/youtube-video-downloader"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <YouTubeIcon className="h-4 w-4 shrink-0 text-red-400 transition-transform group-hover:scale-110" />
                  <span>YouTube &amp; Shorts Downloader</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/instagram-reels-downloader"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <InstagramIcon className="h-4 w-4 shrink-0 text-pink-400 transition-transform group-hover:scale-110" />
                  <span>Instagram Reels Downloader</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/tiktok-video-downloader"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <TikTokIcon className="h-4 w-4 shrink-0 text-cyan-400 transition-transform group-hover:scale-110" />
                  <span>TikTok Video Downloader</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/facebook-video-downloader"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <FacebookIcon className="h-4 w-4 shrink-0 text-blue-400 transition-transform group-hover:scale-110" />
                  <span>Facebook Video Downloader</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/twitter-video-downloader"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <XIcon className="h-3.5 w-3.5 shrink-0 text-slate-200 transition-transform group-hover:scale-110" />
                  <span>X (Twitter) Video Downloader</span>
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Text &amp; Speech AI
            </h4>
            <ul className="mt-3 space-y-2.5 text-sm text-slate-300">
              <li>
                <Link
                  href="/reels-shayari-text-extractor"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <FileText className="h-4 w-4 shrink-0 text-amber-400 transition-transform group-hover:scale-110" />
                  <span>Video &amp; Reels Text Extractor</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/reels-shayari-text-extractor"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <AudioLines className="h-4 w-4 shrink-0 text-indigo-400 transition-transform group-hover:scale-110" />
                  <span>Speech-to-Text Transcription</span>
                </Link>
              </li>
              <li>
                <Link
                  href="/reels-shayari-text-extractor"
                  className="group inline-flex items-center gap-2 transition-colors hover:text-amber-300"
                >
                  <Languages className="h-4 w-4 shrink-0 text-emerald-400 transition-transform group-hover:scale-110" />
                  <span>Hindi / Urdu / Hinglish OCR</span>
                </Link>
              </li>
            </ul>
          </div>

          <div>
            <h4 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
              Responsible Use
            </h4>
            <p className="mt-3 text-xs leading-relaxed text-slate-400">
              SauraClip only accesses publicly available media links. Please respect
              creators&apos; rights, credit original authors when sharing to X, and avoid
              downloading copyrighted content without permission.
            </p>
          </div>
        </div>

        <div className="mt-10 flex flex-col items-center justify-between gap-3 border-t border-white/10 pt-6 text-xs text-slate-500 sm:flex-row">
          <p>&copy; {new Date().getFullYear()} SauraClip. No accounts. No tracking walls.</p>
          <p>Supports YouTube, Instagram, TikTok, Facebook &amp; X</p>
        </div>
      </div>
    </footer>
  );
}
