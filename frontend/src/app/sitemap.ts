import type { MetadataRoute } from "next";

const SITE_URL = process.env.NEXT_PUBLIC_SITE_URL || "https://sauraclip.app";

export default function sitemap(): MetadataRoute.Sitemap {
  const routes = [
    "",
    "/youtube-video-downloader",
    "/instagram-reels-downloader",
    "/tiktok-video-downloader",
    "/facebook-video-downloader",
    "/twitter-video-downloader",
    "/reels-shayari-text-extractor",
  ];

  const now = new Date();
  return routes.map((route) => ({
    url: `${SITE_URL}${route}`,
    lastModified: now,
    changeFrequency: "weekly",
    priority: route === "" ? 1.0 : 0.9,
  }));
}
