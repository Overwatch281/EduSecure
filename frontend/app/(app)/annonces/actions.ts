"use server";

import { revalidatePath } from "next/cache";

import { apiSend, field, type ActionState } from "@/lib/api";

export async function createAnnouncement(_state: ActionState, form: FormData): Promise<ActionState> {
  const audience = field(form, "audience") ?? "ALL";
  const schoolClass = field(form, "school_class");
  const result = await apiSend("POST", "announcements/", {
    title: field(form, "title") ?? "",
    body: field(form, "body") ?? "",
    audience,
    school_class: audience === "CLASS" && schoolClass ? Number(schoolClass) : null,
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { ok: true, message: "Annonce publiée et envoyée aux destinataires." };
}

export async function deleteAnnouncement(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "id");
  if (!id || !/^\d+$/.test(id)) return { error: "Annonce inconnue." };
  const result = await apiSend("DELETE", `announcements/${id}/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { ok: true };
}
