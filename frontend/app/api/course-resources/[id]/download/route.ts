import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, BACKEND_URL } from "@/lib/session";

/** Ouverture d'un support de cours : relaie le fichier depuis Django, qui vérifie les droits et journalise. */
export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) return NextResponse.json({ detail: "Introuvable." }, { status: 404 });
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) return NextResponse.json({ detail: "Non authentifié." }, { status: 401 });

  const upstream = await fetch(`${BACKEND_URL}/api/course-resources/${id}/download/`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  }).catch(() => null);
  if (!upstream) return NextResponse.json({ detail: "Le serveur est injoignable." }, { status: 502 });
  if (!upstream.ok || !upstream.body) {
    // Lien ouvert dans le navigateur : retour à la page Documents avec un message lisible.
    if (request.headers.get("accept")?.includes("text/html")) {
      return NextResponse.redirect(new URL("/cours?erreur=introuvable", request.url), 303);
    }
    return NextResponse.json({ detail: "Ressource introuvable." }, { status: upstream.status === 401 ? 401 : 404 });
  }

  const headers = new Headers({
    "Content-Type": upstream.headers.get("content-type") ?? "application/octet-stream",
    "Content-Disposition": upstream.headers.get("content-disposition") ?? "attachment",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": upstream.headers.get("content-security-policy") ?? "default-src 'none'",
    "Cache-Control": "private, no-store",
  });
  const length = upstream.headers.get("content-length");
  if (length) headers.set("Content-Length", length);
  return new Response(upstream.body, { status: 200, headers });
}
