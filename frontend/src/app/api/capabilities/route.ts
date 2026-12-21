import { NextResponse } from "next/server";

export const maxDuration = 60;

const BACKEND_URL = (process.env.BACKEND_URL || "http://127.0.0.1:8000").replace(/\/+$/, "");

export async function GET() {
  try {
    const res = await fetch(`${BACKEND_URL}/api/capabilities`, {
      cache: "no-store",
    });
    const data = await res.json();
    return NextResponse.json(data, { status: res.status });
  } catch {
    return NextResponse.json(
      { detail: "Backend media engine is offline. Start FastAPI on port 8000." },
      { status: 503 }
    );
  }
}
