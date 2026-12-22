"use server";

import { revalidatePath } from "next/cache";

import { apiSend, apiUpload, field, type ActionState } from "@/lib/api";

const MAX_BYTES = 5 * 1024 * 1024;

export async function uploadDocument(_state: ActionState, form: FormData): Promise<ActionState> {
  const file = form.get("file");
  if (!(file instanceof File) || file.size === 0) return { error: "Choisissez un fichier." };
  if (file.size > MAX_BYTES) return { error: "Fichier trop volumineux (maximum 5 Mo)." };

  const body = new FormData();
  body.set("student", field(form, "student") ?? "");
  body.set("title", field(form, "title") ?? "");
  body.set("category", field(form, "category") ?? "OTHER");
  body.set("visible_to_family", form.get("visible_to_family") === "on" ? "true" : "false");
  if (form.get("is_family") === "1") body.set("visible_to_family", "true");
  body.set("file", file, file.name);

  const result = await apiUpload("documents/", body);
  if (!result.ok) return { error: result.error };
  revalidatePath("/documents");
  return { ok: true, message: "Document déposé." };
}

export async function deleteDocument(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "id");
  if (!id || !/^\d+$/.test(id)) return { error: "Document inconnu." };
  const result = await apiSend("DELETE", `documents/${id}/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/documents");
  return { ok: true };
}
