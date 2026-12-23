import "server-only";

import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

import { ACCESS_COOKIE, BACKEND_URL, type Role } from "./session";

/**
 * En-têtes transmis à Django pour le journal d'audit : adresse du client (posée par Nginx)
 * et navigateur. Django ne lit X-Real-IP que si AUDIT_TRUST_X_REAL_IP est activé.
 */
async function clientHeaders(): Promise<Record<string, string>> {
  const incoming = await headers();
  const ip = incoming.get("x-real-ip");
  const agent = incoming.get("user-agent");
  return { ...(ip ? { "X-Real-IP": ip } : {}), ...(agent ? { "User-Agent": agent } : {}) };
}

export type Me = {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: Role;
  totp_enabled: boolean;
  phone?: string;
  has_avatar?: boolean;
  avatar_version?: string;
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
    headers: { ...(await clientHeaders()), Authorization: `Bearer ${token}`, Accept: "application/json" },
    cache: "no-store",
  });
  if (response.status === 401) redirect("/login");
  if (!response.ok) throw new ApiError(response.status);
  return response.json() as Promise<T>;
}

export function getMe() {
  return apiGet<Me>("auth/me/");
}

export type ActionState = { ok?: boolean; error?: string; message?: string };

const FIELD_LABELS: Record<string, string> = {
  avatar: "Photo",
  email: "E-mail",
  phone: "Téléphone",
  registration_number: "Matricule",
  current_password: "Mot de passe actuel",
  new_password: "Nouveau mot de passe",
  code: "Code",
  password: "Mot de passe",
  first_name: "Prénom",
  last_name: "Nom",
  birth_date: "Date de naissance",
  sex: "Sexe",
  school_class: "Classe",
  student: "Élève",
  date: "Date",
  subject: "Matière",
  title: "Intitulé",
  body: "Message",
  audience: "Destinataires",
  score: "Note",
  evaluation: "Évaluation",
  is_justified: "Justification",
  reason: "Motif",
  coefficient: "Coefficient",
  max_score: "Barème",
  teacher: "Enseignant",
  weekday: "Jour",
  start_time: "Début",
  end_time: "Fin",
  room: "Salle",
  file: "Fichier",
  category: "Catégorie",
  term: "Trimestre",
  instructions: "Consigne",
  due_at: "Date limite",
  text: "Réponse",
  url: "Adresse",
  section: "Chapitre",
  kind: "Type",
};

/** Transforme une erreur de validation DRF en une phrase lisible. */
function formatErrors(data: unknown): string {
  if (!data || typeof data !== "object") return "La demande a été refusée.";
  const parts: string[] = [];
  for (const [field, value] of Object.entries(data as Record<string, unknown>)) {
    const text = Array.isArray(value) ? value.join(" ") : String(value);
    parts.push(field === "detail" || field === "non_field_errors" ? text : `${FIELD_LABELS[field] ?? field} : ${text}`);
  }
  return parts.join(" ") || "La demande a été refusée.";
}

/** Écriture vers l'API Django depuis une Server Action, avec le jeton de la session. */
export async function apiSend(
  method: "POST" | "PATCH" | "DELETE",
  path: string,
  body?: Record<string, unknown>,
): Promise<{ ok: true; data: Record<string, unknown> } | { ok: false; error: string }> {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) redirect("/login");
  const response = await fetch(`${BACKEND_URL}/api/${path}`, {
    method,
    headers: {
      ...(await clientHeaders()),
      Authorization: `Bearer ${token}`,
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    body: body ? JSON.stringify(body) : undefined,
    cache: "no-store",
  }).catch(() => null);
  if (!response) return { ok: false, error: "Le serveur est injoignable." };
  if (response.status === 401) redirect("/login");
  const data = response.status === 204 ? {} : await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 403) return { ok: false, error: "Vous n'avez pas le droit de faire cette action." };
    return { ok: false, error: formatErrors(data) };
  }
  return { ok: true, data };
}

/** Envoi d'un formulaire avec fichier (multipart) vers l'API Django. */
export async function apiUpload(
  path: string,
  form: FormData,
): Promise<{ ok: true; data: Record<string, unknown> } | { ok: false; error: string }> {
  const token = (await cookies()).get(ACCESS_COOKIE)?.value;
  if (!token) redirect("/login");
  const response = await fetch(`${BACKEND_URL}/api/${path}`, {
    method: "POST",
    headers: { ...(await clientHeaders()), Authorization: `Bearer ${token}`, Accept: "application/json" },
    body: form,
    cache: "no-store",
  }).catch(() => null);
  if (!response) return { ok: false, error: "Le serveur est injoignable." };
  if (response.status === 401) redirect("/login");
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    if (response.status === 403) return { ok: false, error: formatErrors(data) };
    if (response.status === 413) return { ok: false, error: "Fichier trop volumineux." };
    return { ok: false, error: formatErrors(data) };
  }
  return { ok: true, data };
}

/** Lit un champ texte d'un formulaire, ou null s'il est vide. */
export function field(form: FormData, name: string): string | null {
  const value = form.get(name);
  return typeof value === "string" && value.trim() !== "" ? value.trim() : null;
}
