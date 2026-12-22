import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, BACKEND_URL } from "@/lib/session";

/** Export CSV du carnet de notes d'un cours : Django vérifie les droits et journalise l'export. */
export async function GET(request: Request, { params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) return NextResponse.json({ detail: "Introuvable." }, { status: 404 });
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) return NextResponse.redirect(new URL("/login", request.url), 303);

  const upstream = await fetch(`${BACKEND_URL}/api/courses/${id}/gradebook/?export=csv`, {
    headers: { Authorization: `Bearer ${token}` },
    cache: "no-store",
  }).catch(() => null);
  if (!upstream) return NextResponse.json({ detail: "Le serveur est injoignable." }, { status: 502 });
  if (!upstream.ok || !upstream.body) {
    return NextResponse.redirect(new URL(`/cours/${id}?erreur=export`, request.url), 303);
  }
  return new Response(upstream.body, {
    status: 200,
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": upstream.headers.get("content-disposition") ?? 'attachment; filename="carnet.csv"',
      "X-Content-Type-Options": "nosniff",
      "Cache-Control": "private, no-store",
    },
  });
}
