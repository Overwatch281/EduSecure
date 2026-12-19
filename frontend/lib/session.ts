// Paramètres de session partagés par le proxy, les routes d'authentification et les pages.
// Les jetons JWT restent dans des cookies httpOnly : le JavaScript du navigateur n'y a jamais accès.

export const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

export const ACCESS_COOKIE = "edusecure_access";
export const REFRESH_COOKIE = "edusecure_refresh";

// Un peu moins que la durée de vie du jeton d'accès côté Django (15 min), pour le renouveler à temps.
export const ACCESS_MAX_AGE = Number(process.env.ACCESS_COOKIE_SECONDS ?? 14 * 60);
export const REFRESH_MAX_AGE = Number(process.env.REFRESH_COOKIE_SECONDS ?? 24 * 60 * 60);

const secure = (process.env.COOKIE_SECURE ?? (process.env.NODE_ENV === "production" ? "true" : "false")) === "true";

export function cookieOptions(maxAge: number) {
  return { httpOnly: true, secure, sameSite: "lax" as const, path: "/", maxAge };
}

export type Role = "ADMIN" | "DIRECTION" | "TEACHER" | "STUDENT" | "PARENT";

export const ROLE_LABELS: Record<Role, string> = {
  ADMIN: "Administrateur",
  DIRECTION: "Direction",
  TEACHER: "Enseignant",
  STUDENT: "Élève",
  PARENT: "Parent",
};

export function isStaff(role: Role) {
  return role === "ADMIN" || role === "DIRECTION";
}

/** Refuse les requêtes POST venant d'un autre site (protection CSRF complémentaire à SameSite). */
export function isSameOrigin(request: Request) {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  try {
    return new URL(origin).host === host;
  } catch {
    return false;
  }
}
