import { NextRequest, NextResponse } from "next/server";

export const maxDuration = 60;

const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export async function GET(req: NextRequest) {
  const url = req.nextUrl.searchParams.get("url") || "";
  const preset = req.nextUrl.searchParams.get("preset") || "best";
  const index = req.nextUrl.searchParams.get("index");

  const upstreamUrl = new URL(`${BACKEND_URL}/api/download`);
  upstreamUrl.searchParams.set("url", url);
  upstreamUrl.searchParams.set("preset", preset);
  if (index !== null && index !== "") {
    upstreamUrl.searchParams.set("index", index);
  }

  try {
    const upstream = await fetch(upstreamUrl.toString(), {
      headers: {
        "x-forwarded-for": req.headers.get("x-forwarded-for") || "127.0.0.1",
      },
    });

    if (!upstream.ok) {
      const errBody = await upstream.text();
      return new NextResponse(errBody, {
        status: upstream.status,
        headers: { "Content-Type": upstream.headers.get("content-type") || "application/json" },
      });
    }

    const headers = new Headers();
    const contentType = upstream.headers.get("content-type");
    const disposition = upstream.headers.get("content-disposition");
    const contentLength = upstream.headers.get("content-length");

    if (contentType) headers.set("Content-Type", contentType);
    if (disposition) headers.set("Content-Disposition", disposition);
    if (contentLength) headers.set("Content-Length", contentLength);

    return new NextResponse(upstream.body, {
      status: 200,
      headers,
    });
  } catch {
    return NextResponse.json(
      { detail: "Download service is unavailable. Make sure the FastAPI backend is running." },
      { status: 503 }
    );
  }
}
