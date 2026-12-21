import Image from "next/image";
import Link from "next/link";

const NAV_LINKS = [
  { href: "/youtube-video-downloader", label: "YouTube" },
  { href: "/instagram-reels-downloader", label: "Instagram" },
  { href: "/tiktok-video-downloader", label: "TikTok" },
  { href: "/facebook-video-downloader", label: "Facebook" },
  { href: "/twitter-video-downloader", label: "X / Twitter" },
  { href: "/reels-shayari-text-extractor", label: "Extract Text" },
];

export function Navbar() {
  return (
    <header className="sticky top-0 z-40 border-b border-white/10 bg-[#07090e]/80 backdrop-blur-xl">
      <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
        <Link href="/" className="group flex items-center gap-2.5">
          <Image
            src="/sauraclip-logo.png"
            alt="SauraClip logo"
            width={40}
            height={40}
            priority
            className="h-9 w-9 shrink-0 object-contain drop-shadow-[0_2px_10px_rgba(249,115,22,0.28)] transition-transform duration-200 group-hover:scale-105 sm:h-10 sm:w-10"
          />
          <span className="text-xl font-extrabold tracking-tight leading-none sm:text-[22px]">
            <span className="text-white">Saura</span>
            <span className="bg-gradient-to-b from-amber-300 via-amber-500 to-orange-600 bg-clip-text text-transparent">
              Clip
            </span>
          </span>
        </Link>

        <nav className="hidden items-center gap-1 md:flex" aria-label="Main navigation">
          {NAV_LINKS.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className="rounded-lg px-3 py-1.5 text-sm font-medium text-slate-300 transition-colors hover:bg-white/5 hover:text-white"
            >
              {item.label}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-300">
            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />
            Free &bull; No Login
          </span>
        </div>
      </div>

      {/* Mobile quick-scroll navigation */}
      <nav
        className="flex items-center gap-2 overflow-x-auto border-t border-white/5 px-4 py-2 md:hidden"
        aria-label="Mobile tool links"
      >
        {NAV_LINKS.map((item) => (
          <Link
            key={item.href}
            href={item.href}
            className="shrink-0 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs font-medium text-slate-200 hover:border-amber-400/40"
          >
            {item.label}
          </Link>
        ))}
      </nav>
    </header>
  );
}
