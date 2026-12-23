import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, BACKEND_URL } from "@/lib/session";

/** Ma photo de profil (seul l'utilisateur connecté y a accès). */
export async function GET() {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) return new NextResponse(null, { status: 401 });
  const upstream = await fetch(`${BACKEND_URL}/api/auth/me/avatar/`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  }).catch(() => null);
  if (!upstream?.ok || !upstream.body) return new NextResponse(null, { status: 404 });
  return new Response(upstream.body, {
    headers: {
      "Content-Type": "image/jpeg",
      "Cache-Control": "private, no-cache",
      "X-Content-Type-Options": "nosniff",
    },
  });
}
