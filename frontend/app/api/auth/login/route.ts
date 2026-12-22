import { NextResponse } from "next/server";

import {
  ACCESS_COOKIE,
  ACCESS_MAX_AGE,
  BACKEND_URL,
  REFRESH_COOKIE,
  REFRESH_MAX_AGE,
  cookieOptions,
  isSameOrigin,
} from "@/lib/session";

export async function POST(request: Request) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Origine refusée." }, { status: 403 });
  }
  const { username, password } = (await request.json().catch(() => ({}))) as {
    username?: string;
    password?: string;
  };

  // Adresse du client, transmise au backend pour le journal d'audit
  // (lue par Django seulement si AUDIT_TRUST_X_REAL_IP est activé).
  const clientIp =
    request.headers.get("x-real-ip") ?? request.headers.get("x-forwarded-for")?.split(",")[0]?.trim();
  const response = await fetch(`${BACKEND_URL}/api/auth/login/`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...(clientIp ? { "X-Real-IP": clientIp } : {}),
      "User-Agent": request.headers.get("user-agent") ?? "edusecure-frontend",
    },
    body: JSON.stringify({ username, password }),
    cache: "no-store",
  }).catch(() => null);

  if (!response) {
    return NextResponse.json({ detail: "Le serveur est injoignable." }, { status: 502 });
  }
  if (!response.ok) {
    const detail =
      response.status === 429
        ? "Trop de tentatives. Réessayez dans une minute."
        : "Identifiant ou mot de passe incorrect.";
    return NextResponse.json({ detail }, { status: response.status === 429 ? 429 : 401 });
  }

  const tokens = (await response.json()) as { access: string; refresh: string };
  const result = NextResponse.json({ ok: true });
  result.cookies.set(ACCESS_COOKIE, tokens.access, cookieOptions(ACCESS_MAX_AGE));
  result.cookies.set(REFRESH_COOKIE, tokens.refresh, cookieOptions(REFRESH_MAX_AGE));
  return result;
}
