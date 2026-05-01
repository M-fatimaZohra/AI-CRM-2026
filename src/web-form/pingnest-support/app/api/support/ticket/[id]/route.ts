import { NextRequest, NextResponse } from "next/server";

const FASTAPI_URL = process.env.FASTAPI_URL ?? "http://localhost:8000";

export async function GET(
  _req: NextRequest,
  { params }: { params: Promise<{ id: string }> }
) {
  const { id } = await params;

  try {
    const res = await fetch(`${FASTAPI_URL}/support/ticket/${id}`, {
      cache: "no-store",
    });

    if (!res.ok) {
      return NextResponse.json({ detail: "Ticket not found" }, { status: res.status });
    }

    const data = await res.json();
    return NextResponse.json(data);
  } catch (err) {
    console.error("Ticket status proxy error:", err);
    return NextResponse.json(
      { detail: "Failed to reach support service." },
      { status: 502 }
    );
  }
}
