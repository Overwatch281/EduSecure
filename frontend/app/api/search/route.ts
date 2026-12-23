import { cookies } from "next/headers";
import { NextResponse, type NextRequest } from "next/server";

import { ACCESS_COOKIE, BACKEND_URL } from "@/lib/session";

/** Recherche globale : relaie la requête vers l'API avec le jeton de session (jamais exposé au navigateur). */
export async function GET(request: NextRequest) {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) return NextResponse.json({ groups: [] }, { status: 401 });
  const q = (request.nextUrl.searchParams.get("q") ?? "").slice(0, 80);
  const upstream = await fetch(`${BACKEND_URL}/api/search/?q=${encodeURIComponent(q)}`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  }).catch(() => null);
  if (!upstream) return NextResponse.json({ groups: [] }, { status: 502 });
  const data = await upstream.json().catch(() => ({ groups: [] }));
  return NextResponse.json(data, { status: upstream.status, headers: { "Cache-Control": "private, no-store" } });
}
