import { NextResponse, type NextRequest } from "next/server";

import {
  ACCESS_COOKIE,
  ACCESS_MAX_AGE,
  BACKEND_URL,
  REFRESH_COOKIE,
  REFRESH_MAX_AGE,
  cookieOptions,
} from "./lib/session";

const PUBLIC_PATHS = [
  "/login",
  "/api/auth/login",
  "/api/auth/password-reset",
  "/mot-de-passe-oublie",
  "/mot-de-passe",
  "/verifier",
];

/**
 * Protège toutes les pages : sans session valide, redirection vers /login.
 * Si le jeton d'accès a expiré mais que le jeton de rafraîchissement est valide,
 * on obtient un nouveau couple de jetons avant d'afficher la page.
 */
export async function proxy(request: NextRequest) {
  const { pathname } = request.nextUrl;
  if (PUBLIC_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`))) {
    return NextResponse.next();
  }

  if (request.cookies.get(ACCESS_COOKIE)) return NextResponse.next();

  const refresh = request.cookies.get(REFRESH_COOKIE)?.value;
  if (refresh) {
    const response = await fetch(`${BACKEND_URL}/api/auth/refresh/`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh }),
      cache: "no-store",
    }).catch(() => null);

    if (response?.ok) {
      const tokens = (await response.json()) as { access: string; refresh?: string };
      // Rendre le nouveau jeton visible pour le rendu de cette même requête.
      request.cookies.set(ACCESS_COOKIE, tokens.access);
      const next = NextResponse.next({ request: { headers: request.headers } });
      next.cookies.set(ACCESS_COOKIE, tokens.access, cookieOptions(ACCESS_MAX_AGE));
      if (tokens.refresh) next.cookies.set(REFRESH_COOKIE, tokens.refresh, cookieOptions(REFRESH_MAX_AGE));
      return next;
    }
  }

  if (pathname.startsWith("/api/")) {
    return NextResponse.json({ detail: "Non authentifié." }, { status: 401 });
  }
  const login = new URL("/login", request.url);
  const redirect = NextResponse.redirect(login);
  redirect.cookies.delete(REFRESH_COOKIE);
  return redirect;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico).*)"],
};
