import type { Metadata } from "next";
import {
  JetBrains_Mono,
  Noto_Nastaliq_Urdu,
  Noto_Sans_Devanagari,
  Nunito,
} from "next/font/google";
import "./globals.css";

const nunito = Nunito({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-nunito",
  display: "swap",
});

const mono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

const devanagari = Noto_Sans_Devanagari({
  subsets: ["devanagari"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-devanagari",
  display: "swap",
});

const urdu = Noto_Nastaliq_Urdu({
  subsets: ["arabic"],
  weight: ["400", "600", "700"],
  variable: "--font-urdu",
  display: "swap",
});

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || "https://sauraclip.app";

export const metadata: Metadata = {
  metadataBase: new URL(SITE_URL),
  title: {
    default: "SauraClip — Download Videos, Extract Text & Transcribe Speech",
    template: "%s | SauraClip",
  },
  description:
    "Turn any social media video into something more. Download HD MP4 or MP3, transcribe spoken words, and capture on-screen text, quotes, and Shayari from YouTube, Instagram, TikTok, Facebook, and X.",
  openGraph: {
    type: "website",
    siteName: "SauraClip",
    title: "SauraClip — Download Videos, Extract Text & Transcribe Speech",
    description:
      "Download videos, extract audio, transcribe speech, and capture on-screen text & quotes from YouTube, Instagram, TikTok, Facebook, and X.",
  },
  twitter: {
    card: "summary_large_image",
    title: "SauraClip — Video Downloader, Text Extractor & Speech Transcriber",
    description:
      "Free, login-free social video downloader & AI text/speech extractor with 1-click share to X.",
  },
  robots: {
    index: true,
    follow: true,
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      suppressHydrationWarning
      className={`${nunito.variable} ${mono.variable} ${devanagari.variable} ${urdu.variable}`}
    >
      <body
        suppressHydrationWarning
        className="font-sans antialiased bg-mesh selection:bg-amber-400/30 selection:text-amber-100"
      >
        {children}
      </body>
    </html>
  );
}
