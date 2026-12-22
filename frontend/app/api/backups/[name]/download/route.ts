import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, BACKEND_URL } from "@/lib/session";

const NAME = /^edusecure-\d{8}-\d{6}(-\d{1,3})?\.esbk$/;

/** Téléchargement d'une sauvegarde chiffrée (administrateurs ; Django vérifie et journalise). */
export async function GET(request: Request, { params }: { params: Promise<{ name: string }> }) {
  const { name } = await params;
  if (!NAME.test(name)) return NextResponse.json({ detail: "Introuvable." }, { status: 404 });
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) return NextResponse.json({ detail: "Non authentifié." }, { status: 401 });

  const upstream = await fetch(`${BACKEND_URL}/api/backups/${name}/download/`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  }).catch(() => null);
  if (!upstream) return NextResponse.json({ detail: "Le serveur est injoignable." }, { status: 502 });
  if (!upstream.ok || !upstream.body) {
    if (request.headers.get("accept")?.includes("text/html")) {
      return NextResponse.redirect(new URL("/administration/sauvegardes?erreur=introuvable", request.url), 303);
    }
    return NextResponse.json({ detail: "Sauvegarde introuvable." }, { status: upstream.status === 401 ? 401 : 404 });
  }
  const headers = new Headers({
    "Content-Type": "application/octet-stream",
    "Content-Disposition": `attachment; filename="${name}"`,
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "private, no-store",
  });
  const length = upstream.headers.get("content-length");
  if (length) headers.set("Content-Length", length);
  return new Response(upstream.body, { status: 200, headers });
}
