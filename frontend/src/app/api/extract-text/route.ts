import { NextRequest, NextResponse } from "next/server";

export const maxDuration = 60;

const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export async function POST(req: NextRequest) {
  try {
    const body = await req.json();
    const res = await fetch(`${BACKEND_URL}/api/extract-text`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "x-forwarded-for": req.headers.get("x-forwarded-for") || "127.0.0.1",
      },
      body: JSON.stringify(body),
    });
    const raw = await res.text();
    try {
      const data = JSON.parse(raw);
      return NextResponse.json(data, { status: res.status });
    } catch {
      return NextResponse.json(
        { detail: `Extraction backend returned a non-JSON response (HTTP ${res.status}).` },
        { status: res.status >= 400 ? res.status : 502 }
      );
    }
  } catch {
    return NextResponse.json(
      { detail: "Could not reach extraction backend. Make sure the FastAPI server is running." },
      { status: 503 }
    );
  }
}
