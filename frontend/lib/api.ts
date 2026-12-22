import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { ACCESS_COOKIE, BACKEND_URL, type Role } from "./session";

export type Me = {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: Role;
};

export type Page<T> = { count: number; next: string | null; previous: string | null; results: T[] };

export class ApiError extends Error {
  constructor(public status: number) {
    super(`Erreur API ${status}`);
  }
}

/** Appel GET à l'API Django depuis un composant serveur, avec le jeton de la session. */
export async function apiGet<T>(path: string): Promise<T> {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) redirect("/login");
  const response = await fetch(`${BACKEND_URL}/api/${path}`, {
    headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
    cache: "no-store",
  });
  if (response.status === 401) redirect("/login");
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

export function getMe() {
  return apiGet<Me>("auth/me/");
}
