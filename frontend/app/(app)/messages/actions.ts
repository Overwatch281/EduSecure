"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { ApiError, apiGet, apiSend, field, type ActionState } from "@/lib/api";
import type { Contact } from "@/lib/messages";

function id(form: FormData, name = "id") {
  const value = field(form, name);
  return value && /^\d+$/.test(value) ? value : null;
}

/** Recherche de destinataires autorisés (appelée depuis le sélecteur). */
export async function searchContacts(query: string): Promise<Contact[]> {
  const q = query.trim();
  if (q.length < 2) return [];
  return apiGet<Contact[]>(`conversations/contacts/?q=${encodeURIComponent(q.slice(0, 60))}`).catch((e) => {
    if (e instanceof ApiError) return [];
    throw e;
  });
}

export async function sendMessage(_state: ActionState, form: FormData): Promise<ActionState> {
  const recipients = form
    .getAll("recipients")
    .map(String)
    .filter((v) => /^\d+$/.test(v))
    .map(Number);
  if (!recipients.length) return { error: "Choisissez au moins un destinataire." };
  const result = await apiSend("POST", "conversations/", {
    subject: field(form, "subject") ?? "",
    body: field(form, "body") ?? "",
    recipients,
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  redirect(`/messages/${result.data.id}`);
}

export async function replyMessage(_state: ActionState, form: FormData): Promise<ActionState> {
  const conversation = id(form, "conversation");
  if (!conversation) return { error: "Conversation inconnue." };
  const result = await apiSend("POST", `conversations/${conversation}/reply/`, { body: field(form, "body") ?? "" });
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  return { ok: true };
}

export async function archiveConversation(_state: ActionState, form: FormData): Promise<ActionState> {
  const conversation = id(form, "conversation");
  if (!conversation) return { error: "Conversation inconnue." };
  const archived = field(form, "archived") === "true";
  const result = await apiSend("POST", `conversations/${conversation}/archive/`, { archived });
  if (!result.ok) return { error: result.error };
  revalidatePath("/", "layout");
  redirect(archived ? "/messages" : `/messages/${conversation}`);
}
