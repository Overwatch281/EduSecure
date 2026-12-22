"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { apiSend, field, type ActionState } from "@/lib/api";

function id(form: FormData, name = "id") {
  const value = field(form, name);
  return value && /^\d+$/.test(value) ? value : null;
}

function done(message?: string): ActionState {
  revalidatePath("/cours", "layout");
  return { ok: true, message };
}

export async function createDiscussion(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form, "course");
  if (!course) return { error: "Cours inconnu." };
  const result = await apiSend("POST", "forum-discussions/", {
    course: Number(course),
    title: field(form, "title") ?? "",
    body: field(form, "body") ?? "",
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/cours", "layout");
  redirect(`/cours/${course}/forum/${result.data.id}`);
}

export async function replyDiscussion(_state: ActionState, form: FormData): Promise<ActionState> {
  const discussion = id(form, "discussion");
  if (!discussion) return { error: "Discussion inconnue." };
  const result = await apiSend("POST", "forum-posts/", {
    discussion: Number(discussion),
    body: field(form, "body") ?? "",
  });
  return result.ok ? done("Réponse publiée.") : { error: result.error };
}

export async function editPost(_state: ActionState, form: FormData): Promise<ActionState> {
  const post = id(form);
  if (!post) return { error: "Message inconnu." };
  const result = await apiSend("PATCH", `forum-posts/${post}/`, { body: field(form, "body") ?? "" });
  return result.ok ? done("Message modifié.") : { error: result.error };
}

export async function deletePost(_state: ActionState, form: FormData): Promise<ActionState> {
  const post = id(form);
  if (!post) return { error: "Message inconnu." };
  const result = await apiSend("DELETE", `forum-posts/${post}/`);
  return result.ok ? done() : { error: result.error };
}

export async function moderateDiscussion(_state: ActionState, form: FormData): Promise<ActionState> {
  const discussion = id(form);
  if (!discussion) return { error: "Discussion inconnue." };
  const key = field(form, "field");
  if (key !== "is_pinned" && key !== "is_locked") return { error: "Action inconnue." };
  const result = await apiSend("PATCH", `forum-discussions/${discussion}/`, { [key]: field(form, "value") === "true" });
  return result.ok ? done() : { error: result.error };
}

export async function deleteDiscussion(_state: ActionState, form: FormData): Promise<ActionState> {
  const discussion = id(form);
  const course = id(form, "course");
  if (!discussion || !course) return { error: "Discussion inconnue." };
  const result = await apiSend("DELETE", `forum-discussions/${discussion}/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/cours", "layout");
  redirect(`/cours/${course}/forum`);
}
