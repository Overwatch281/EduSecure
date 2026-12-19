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
  const { username, password, otp } = (await request.json().catch(() => ({}))) as {
    username?: string;
    password?: string;
    otp?: string;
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
    body: JSON.stringify({ username, password, otp }),
    cache: "no-store",
  }).catch(() => null);

  if (!response) {
    return NextResponse.json({ detail: "Le serveur est injoignable." }, { status: 502 });
  }
  if (!response.ok) {
    if (response.status === 429) {
      return NextResponse.json({ detail: "Trop de tentatives. Réessayez dans une minute." }, { status: 429 });
    }
    // On ne relaie que les champs connus de la réponse du backend.
    const body = (await response.json().catch(() => ({}))) as { detail?: unknown; otp_required?: unknown; locked?: unknown };
    return NextResponse.json(
      {
        detail: typeof body.detail === "string" ? body.detail : "Identifiant ou mot de passe incorrect.",
        otp_required: body.otp_required === true,
        locked: body.locked === true,
      },
      { status: 401 },
    );
  }

  const tokens = (await response.json()) as { access: string; refresh: string };
  const result = NextResponse.json({ ok: true });
  result.cookies.set(ACCESS_COOKIE, tokens.access, cookieOptions(ACCESS_MAX_AGE));
  result.cookies.set(REFRESH_COOKIE, tokens.refresh, cookieOptions(REFRESH_MAX_AGE));
  return result;
}
