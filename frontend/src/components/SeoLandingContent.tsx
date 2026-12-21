import Link from "next/link";
import {
  AudioLines,
  Download,
  Eye,
  Languages,
  Share2,
  ShieldCheck,
  Sparkles,
  Zap,
} from "lucide-react";
import type { SeoPageConfig } from "@/lib/seo-pages";
import { Navbar } from "./Navbar";
import { Footer } from "./Footer";
import { StudioWorkbench } from "./StudioWorkbench";

interface SeoLandingContentProps {
  config: SeoPageConfig;
}

const FEATURES = [
  {
    icon: Download,
    accent: "text-amber-300 bg-amber-500/10 border-amber-500/25",
    tag: "HD MP4 & MP3",
    title: "Download videos and audio",
    description:
      "Get video or audio from supported social media links-YouTube, Instagram, TikTok, Facebook, and X up to 1080p.",
  },
  {
    icon: AudioLines,
    accent: "text-indigo-300 bg-indigo-500/10 border-indigo-500/25",
    tag: "Voice & Audio",
    title: "Speech to text",
    description:
      "Convert conversations, speeches, commentary, and voiceovers into clean, readable text.",
  },
  {
    icon: Eye,
    accent: "text-emerald-300 bg-emerald-500/10 border-emerald-500/25",
    tag: "Visual OCR",
    title: "Extract Shayari and quotes",
    description:
      "Capture poetry, quotes, and written content appearing on screen while filtering out watermarks and duplicate frames.",
  },
  {
    icon: Languages,
    accent: "text-cyan-300 bg-cyan-500/10 border-cyan-500/25",
    tag: "Multi-Script",
    title: "Multilingual transcription",
    description:
      "Extract content in Hindi, Urdu, Hinglish, and English with native Devanagari and RTL Urdu typography.",
  },
  {
    icon: Share2,
    accent: "text-violet-300 bg-violet-500/10 border-violet-500/25",
    tag: "Instant Export",
    title: "1-Click Share to X",
    description:
      "Edit extracted lines, copy with one tap, save as .txt, or launch a pre-filled X post.",
  },
  {
    icon: ShieldCheck,
    accent: "text-teal-300 bg-teal-500/10 border-teal-500/25",
    tag: "Private & Fast",
    title: "100% Free & No Login",
    description:
      "No accounts, no app installs, and no pop-up traps. Works smoothly on mobile and desktop browsers.",
  },
];

export function SeoLandingContent({ config }: SeoLandingContentProps) {
  const softwareSchema = {
    "@context": "https://schema.org",
    "@type": "SoftwareApplication",
    name: "SauraClip",
    applicationCategory: "MultimediaApplication",
    operatingSystem: "Web",
    offers: {
      "@type": "Offer",
      price: "0",
      priceCurrency: "USD",
    },
    description: config.metaDescription,
  };

  const faqSchema = {
    "@context": "https://schema.org",
    "@type": "FAQPage",
    mainEntity: config.faqs.map((faq) => ({
      "@type": "Question",
      name: faq.question,
      acceptedAnswer: {
        "@type": "Answer",
        text: faq.answer,
      },
    })),
  };

  return (
    <div className="flex min-h-screen flex-col">
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(softwareSchema) }}
      />
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(faqSchema) }}
      />

      <Navbar />

      <main className="flex-1 px-4 pt-7 sm:px-6 sm:pt-10">
        {/* Hero */}
        <section className="mx-auto max-w-4xl text-center">
          <div className="inline-flex items-center gap-2 rounded-full border border-amber-400/25 bg-amber-400/10 px-3.5 py-1 text-xs font-medium tracking-wide text-amber-300">
            <Sparkles className="h-3.5 w-3.5 shrink-0" />
            {config.badge}
          </div>

          <h1 className="font-display mt-5 text-4xl font-bold leading-[1.2] tracking-[-0.04em] text-white sm:text-5xl lg:text-[60px] lg:leading-[75px] lg:tracking-[-3px]">
            {config.headline}
            <span className="block bg-gradient-to-r from-amber-300 via-orange-400 to-indigo-400 bg-clip-text text-transparent">
              {config.highlight}
            </span>
          </h1>

          <p className="mx-auto mt-4 max-w-3xl text-balance text-base leading-relaxed text-slate-300/95 sm:text-[17px]">
            {config.subheadline}
          </p>
        </section>

        {/* Interactive Workbench */}
        <section className="mt-6 sm:mt-8" aria-label="Video Downloader and Text Extractor">
          <StudioWorkbench
            defaultTab={config.defaultTab}
            focusPlatform={config.focusPlatform}
          />
        </section>

        {/* How It Works */}
        <section className="mx-auto mt-16 max-w-5xl">
          <div className="text-center">
            <h2 className="font-display text-xl font-bold tracking-tight text-white sm:text-2xl">
              How It Works in 3 Fast Steps
            </h2>
            <p className="mt-2 text-sm text-slate-400">
              Built for instant speed on mobile, tablet, and desktop browsers.
            </p>
          </div>

          <div className="mt-7 grid gap-4 sm:grid-cols-3">
            {config.steps.map((step, index) => (
              <div
                key={step.title}
                className="glass-panel rounded-2xl p-5 transition hover:border-white/20"
              >
                <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-amber-400/15 font-mono text-sm font-bold text-amber-300">
                  0{index + 1}
                </span>
                <h3 className="mt-4 text-base font-bold text-white">{step.title}</h3>
                <p className="mt-2 text-sm leading-relaxed text-slate-400">
                  {step.description}
                </p>
              </div>
            ))}
          </div>
        </section>

        {/* Capabilities Grid */}
        <section className="mx-auto mt-16 max-w-6xl">
          <div className="flex flex-col items-start justify-between gap-4 sm:flex-row sm:items-end">
            <div>
              <h2 className="font-display text-xl font-bold tracking-tight text-white sm:text-2xl">
                Everything You Need, Zero Clutter
              </h2>
              <p className="mt-2 text-sm text-slate-400">
                Download full videos or capture on-screen text, quotes, and spoken takeaways.
              </p>
            </div>
            <Link
              href="/reels-shayari-text-extractor"
              className="inline-flex items-center gap-1.5 text-sm font-semibold text-amber-300 hover:text-amber-200"
            >
              <Zap className="h-4 w-4" />
              Try Text &amp; Speech Extractor &rarr;
            </Link>
          </div>

          <div className="mt-7 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map((item) => {
              const Icon = item.icon;
              return (
                <article
                  key={item.title}
                  className="glass-panel group rounded-2xl p-5 transition duration-200 hover:-translate-y-0.5 hover:border-white/20"
                >
                  <div className="flex items-center justify-between gap-3">
                    <div
                      className={`flex h-10 w-10 items-center justify-center rounded-xl border ${item.accent}`}
                    >
                      <Icon className="h-5 w-5" />
                    </div>
                    <span className="rounded-full border border-white/10 bg-white/[0.04] px-2.5 py-0.5 text-[11px] font-medium text-slate-300">
                      {item.tag}
                    </span>
                  </div>
                  <h3 className="mt-4 text-base font-bold text-white">{item.title}</h3>
                  <p className="mt-2 text-sm leading-relaxed text-slate-400">
                    {item.description}
                  </p>
                </article>
              );
            })}
          </div>
        </section>

        {/* FAQ Section */}
        <section className="mx-auto mt-16 max-w-4xl">
          <h2 className="font-display text-center text-xl font-bold tracking-tight text-white sm:text-2xl">
            Frequently Asked Questions
          </h2>
          <div className="mt-8 space-y-3">
            {config.faqs.map((faq) => (
              <details
                key={faq.question}
                className="glass-panel group rounded-2xl p-5 open:border-amber-400/30"
              >
                <summary className="cursor-pointer list-none text-base font-semibold text-white marker:hidden">
                  <div className="flex items-center justify-between gap-4">
                    <span>{faq.question}</span>
                    <span className="text-xl text-slate-400 transition group-open:rotate-45">
                      +
                    </span>
                  </div>
                </summary>
                <p className="mt-3 text-sm leading-relaxed text-slate-300">{faq.answer}</p>
              </details>
            ))}
          </div>
        </section>
      </main>

      <Footer />
    </div>
  );
}
