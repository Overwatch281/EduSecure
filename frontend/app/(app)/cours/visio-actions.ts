"use server";

import { revalidatePath } from "next/cache";

import { apiSend, field, type ActionState } from "@/lib/api";

function id(form: FormData, name = "id") {
  const value = field(form, name);
  return value && /^\d+$/.test(value) ? value : null;
}

function done(message?: string): ActionState {
  revalidatePath("/cours", "layout");
  return { ok: true, message };
}

export async function createSession(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form, "course");
  if (!course) return { error: "Cours inconnu." };
  const starts = field(form, "starts_at");
  if (!starts) return { error: "Indiquez la date et l'heure de début." };
  const jitsi = field(form, "link_kind") !== "own";
  const result = await apiSend("POST", "virtual-sessions/", {
    course: Number(course),
    title: field(form, "title") ?? "",
    description: field(form, "description") ?? "",
    starts_at: starts,
    duration_minutes: Number(field(form, "duration_minutes") ?? 60),
    generate_jitsi: jitsi,
    url: jitsi ? "" : (field(form, "url") ?? ""),
    is_visible: form.get("is_visible") === "on",
  });
  if (!result.ok) return { error: result.error };
  return done(
    form.get("is_visible") === "on"
      ? "Classe virtuelle planifiée. Les élèves et les parents sont prévenus."
      : "Classe virtuelle planifiée (masquée).",
  );
}

export async function updateSession(_state: ActionState, form: FormData): Promise<ActionState> {
  const session = id(form);
  if (!session) return { error: "Séance inconnue." };
  const body: Record<string, unknown> = {};
  for (const key of ["title", "description", "url", "recording_url"]) {
    if (form.has(key)) body[key] = field(form, key) ?? "";
  }
  if (form.has("starts_at")) body.starts_at = field(form, "starts_at");
  if (form.has("duration_minutes")) body.duration_minutes = Number(field(form, "duration_minutes") ?? 60);
  const toggle = form.has("is_visible");
  if (toggle) body.is_visible = field(form, "is_visible") === "true";
  const result = await apiSend("PATCH", `virtual-sessions/${session}/`, body);
  if (!result.ok) return { error: result.error };
  // Le bouton masquer / montrer change de libellé : pas de message en plus.
  return done(toggle ? undefined : "Séance mise à jour. Si la date a changé, les familles sont prévenues.");
}

export async function deleteSession(_state: ActionState, form: FormData): Promise<ActionState> {
  const session = id(form);
  if (!session) return { error: "Séance inconnue." };
  const result = await apiSend("DELETE", `virtual-sessions/${session}/`);
  return result.ok ? done("Séance supprimée.") : { error: result.error };
}
