"use server";

import { revalidatePath } from "next/cache";

import { apiSend, apiUpload, field, type ActionState } from "@/lib/api";

const MAX_BYTES = 50 * 1024 * 1024;

function id(form: FormData, name = "id") {
  const value = field(form, name);
  return value && /^\d+$/.test(value) ? value : null;
}

function done(message?: string): ActionState {
  revalidatePath("/cours", "layout");
  return { ok: true, message };
}

export async function createCourse(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "courses/", {
    school_class: Number(field(form, "school_class")),
    subject: Number(field(form, "subject")),
    title: field(form, "title") ?? "",
    summary: field(form, "summary") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return done("Cours créé. Ajoutez des chapitres puis publiez-le.");
}

export async function updateCourse(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form);
  if (!course) return { error: "Cours inconnu." };
  const result = await apiSend("PATCH", `courses/${course}/`, {
    title: field(form, "title") ?? "",
    summary: field(form, "summary") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return done("Cours enregistré.");
}

export async function setCoursePublished(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form);
  if (!course) return { error: "Cours inconnu." };
  const result = await apiSend("PATCH", `courses/${course}/`, { is_published: field(form, "published") === "true" });
  if (!result.ok) return { error: result.error };
  return done();
}

export async function createSection(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form, "course");
  if (!course) return { error: "Cours inconnu." };
  const result = await apiSend("POST", "course-sections/", {
    course: Number(course),
    title: field(form, "title") ?? "",
    summary: field(form, "summary") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return done("Chapitre ajouté.");
}

export async function setSectionVisible(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form);
  if (!section) return { error: "Chapitre inconnu." };
  const result = await apiSend("PATCH", `course-sections/${section}/`, {
    is_visible: field(form, "visible") === "true",
  });
  return result.ok ? done() : { error: result.error };
}

export async function deleteSection(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form);
  if (!section) return { error: "Chapitre inconnu." };
  const result = await apiSend("DELETE", `course-sections/${section}/`);
  return result.ok ? done() : { error: result.error };
}

export async function moveSection(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form);
  if (!section) return { error: "Chapitre inconnu." };
  const result = await apiSend("POST", `course-sections/${section}/move/`, { direction: field(form, "direction") });
  return result.ok ? done() : { error: result.error };
}

export async function createResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form, "section");
  if (!section) return { error: "Chapitre inconnu." };
  const kind = field(form, "kind") ?? "";
  const body = new FormData();
  body.set("section", section);
  body.set("kind", kind);
  body.set("title", field(form, "title") ?? "");
  body.set("description", field(form, "description") ?? "");
  if (kind === "LINK") body.set("url", field(form, "url") ?? "");
  if (kind === "PAGE") body.set("body", field(form, "body") ?? "");
  if (kind === "FILE") {
    const file = form.get("file");
    if (!(file instanceof File) || file.size === 0) return { error: "Choisissez un fichier." };
    if (file.size > MAX_BYTES) return { error: "Fichier trop volumineux (maximum 50 Mo)." };
    body.set("file", file, file.name);
  }
  const result = await apiUpload("course-resources/", body);
  if (!result.ok) return { error: result.error };
  return done("Ressource ajoutée.");
}

export async function setResourceVisible(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("PATCH", `course-resources/${resource}/`, {
    is_visible: field(form, "visible") === "true",
  });
  return result.ok ? done() : { error: result.error };
}

export async function deleteResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("DELETE", `course-resources/${resource}/`);
  return result.ok ? done() : { error: result.error };
}

export async function moveResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("POST", `course-resources/${resource}/move/`, { direction: field(form, "direction") });
  return result.ok ? done() : { error: result.error };
}

export async function completeResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("POST", `course-resources/${resource}/complete/`, {
    done: field(form, "done") === "true",
  });
  return result.ok ? done() : { error: result.error };
}
