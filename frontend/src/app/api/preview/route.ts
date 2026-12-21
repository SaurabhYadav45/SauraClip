import { NextRequest, NextResponse } from "next/server";

export const maxDuration = 60;

const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export async function GET(req: NextRequest) {
  const url = req.nextUrl.searchParams.get("url") || "";
  const index = req.nextUrl.searchParams.get("index");
  const upstreamHeaders: Record<string, string> = {
    "x-forwarded-for": req.headers.get("x-forwarded-for") || "127.0.0.1",
  };
  const range = req.headers.get("range");
  if (range) {
    upstreamHeaders["range"] = range;
  }

  const upstreamUrl = new URL(`${BACKEND_URL}/api/preview`);
  upstreamUrl.searchParams.set("url", url);
  if (index !== null && index !== "") {
    upstreamUrl.searchParams.set("index", index);
  }

  try {
    const upstream = await fetch(upstreamUrl.toString(), {
      headers: upstreamHeaders,
      cache: "no-store",
    });

    if (!upstream.ok && upstream.status !== 206) {
      const errBody = await upstream.text();
      return new NextResponse(errBody, {
        status: upstream.status,
        headers: {
          "Content-Type": upstream.headers.get("content-type") || "application/json",
        },
      });
    }

    const headers = new Headers();
    for (const name of [
      "content-type",
      "content-length",
      "content-range",
      "accept-ranges",
      "cache-control",
    ]) {
      const val = upstream.headers.get(name);
      if (val) headers.set(name, val);
    }

    return new NextResponse(upstream.body, {
      status: upstream.status,
      headers,
    });
  } catch {
    return NextResponse.json(
      { detail: "Preview service is unavailable. Make sure the FastAPI backend is running." },
      { status: 503 }
    );
  }
}
