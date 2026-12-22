import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, BACKEND_URL } from "@/lib/session";

/**
 * Rejoindre une classe virtuelle : Django vérifie l'horaire et les droits, enregistre la présence
 * et renvoie le lien, vers lequel on redirige. Formulaire POST du même site uniquement.
 */
export async function POST(request: Request, { params }: { params: Promise<{ sid: string }> }) {
  const { sid } = await params;
  if (!/^\d+$/.test(sid)) return NextResponse.json({ detail: "Introuvable." }, { status: 404 });
  const origin = request.headers.get("origin");
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  if (!origin || !host || URL.canParse(origin) === false || new URL(origin).host !== host) {
    return NextResponse.json({ detail: "Requête refusée." }, { status: 403 });
  }
  // Retour sur la page d'origine (chemin seulement) si la classe n'est pas ouverte.
  const referer = request.headers.get("referer");
  const path = referer && URL.canParse(referer) ? new URL(referer).pathname : "/cours";
  const back = new URL(/^\/[^/\\]/.test(path) ? path : "/cours", request.url);
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) return NextResponse.redirect(new URL("/login", request.url), 303);

  const upstream = await fetch(`${BACKEND_URL}/api/virtual-sessions/${sid}/join/`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
    cache: "no-store",
  }).catch(() => null);
  const data = upstream?.ok ? await upstream.json().catch(() => null) : null;
  const url = typeof data?.url === "string" && data.url.startsWith("https://") ? data.url : null;
  if (!url) {
    back.searchParams.set("visio", "fermee");
    return NextResponse.redirect(back, 303);
  }
  return NextResponse.redirect(url, 303);
}
