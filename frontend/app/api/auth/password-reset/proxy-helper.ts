import { NextResponse } from "next/server";

import { BACKEND_URL, isSameOrigin } from "@/lib/session";

/** Relaie une demande publique (sans session) vers l'API Django, en ne gardant que les champs prévus. */
export async function forward(request: Request, path: string, fields: string[]) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Origine refusée." }, { status: 403 });
  }
  const input = (await request.json().catch(() => ({}))) as Record<string, unknown>;
  const body = Object.fromEntries(fields.map((f) => [f, typeof input[f] === "string" ? input[f] : ""]));
  const clientIp =
    request.headers.get("x-real-ip") ?? request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  const response = await fetch(`${BACKEND_URL}/api/${path}`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(clientIp ? { "X-Real-IP": clientIp } : {}),
      "User-Agent": request.headers.get("user-agent") ?? "edusecure-frontend",
    },
    body: JSON.stringify(body),
    cache: "no-store",
  }).catch(() => null);
  if (!response) return NextResponse.json({ detail: "Le serveur est injoignable." }, { status: 502 });
  if (response.status === 429) {
    return NextResponse.json({ detail: "Trop de demandes. Réessayez plus tard." }, { status: 429 });
  }
  const data = (await response.json().catch(() => ({}))) as Record<string, unknown>;
  const messages = Object.entries(data).map(([key, value]) => {
    const text = Array.isArray(value) ? value.join(" ") : String(value);
    return key === "new_password" ? `Mot de passe : ${text}` : text;
  });
  return NextResponse.json({ detail: messages.join(" ") }, { status: response.ok ? 200 : 400 });
}
