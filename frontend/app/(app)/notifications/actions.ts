"use server";

import { revalidatePath } from "next/cache";

import { apiSend, field, type ActionState } from "@/lib/api";

export async function markRead(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "id");
  if (!id || !/^\d+$/.test(id)) return { error: "Notification inconnue." };
  const result = await apiSend("POST", `notifications/${id}/read/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { ok: true };
}

export async function markAllRead(): Promise<ActionState> {
  const result = await apiSend("POST", "notifications/read_all/");
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { ok: true, message: "Toutes les notifications sont lues." };
}
