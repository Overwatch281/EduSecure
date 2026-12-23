"use server";

import { revalidatePath } from "next/cache";

import { apiSend, apiUpload, field, type ActionState } from "@/lib/api";

export async function updateContact(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("PATCH", "auth/me/", {
    email: field(form, "email") ?? "",
    phone: field(form, "phone") ?? "",
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/profil");
  return { ok: true, message: "Coordonnées enregistrées." };
}

export async function uploadAvatar(_state: ActionState, form: FormData): Promise<ActionState> {
  const file = form.get("avatar");
  if (!(file instanceof File) || file.size === 0) return { error: "Choisissez une image." };
  const body = new FormData();
  body.append("avatar", file);
  const result = await apiUpload("auth/me/avatar/", body);
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { ok: true, message: "Photo enregistrée." };
}

export async function removeAvatar(): Promise<ActionState> {
  const result = await apiSend("DELETE", "auth/me/avatar/");
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { ok: true, message: "Photo retirée." };
}
