import { cookies } from "next/headers";
import { NextResponse } from "next/server";

import { ACCESS_COOKIE, BACKEND_URL, REFRESH_COOKIE, isSameOrigin } from "@/lib/session";

export async function POST(request: Request) {
  if (!isSameOrigin(request)) {
    return NextResponse.json({ detail: "Origine refusée." }, { status: 403 });
  }
  const store = await cookies();
  const access = store.get(ACCESS_COOKIE)?.value;
  const refresh = store.get(REFRESH_COOKIE)?.value;

  if (access && refresh) {
    // Révoque le jeton côté serveur ; en cas d'échec, les cookies sont quand même effacés.
    await fetch(`${BACKEND_URL}/api/auth/logout/`, {
      method: "POST",
      headers: { "Content-Type": "application/json", Authorization: `Bearer ${access}` },
      body: JSON.stringify({ refresh }),
      cache: "no-store",
    }).catch(() => null);
  }

  const response = NextResponse.redirect(new URL("/login", request.url), 303);
  response.cookies.delete(ACCESS_COOKIE);
  response.cookies.delete(REFRESH_COOKIE);
  return response;
}
