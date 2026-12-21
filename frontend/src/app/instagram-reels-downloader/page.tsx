import type { Metadata } from "next";
import { SEO_PAGES } from "@/lib/seo-pages";
import { SeoLandingContent } from "@/components/SeoLandingContent";

const page = SEO_PAGES.instagram;

export const metadata: Metadata = {
  title: page.metaTitle,
  description: page.metaDescription,
  keywords: page.keywords,
  alternates: { canonical: page.slug },
};

export default function InstagramDownloaderPage() {
  return <SeoLandingContent config={page} />;
}
