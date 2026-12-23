"use server";

import { apiSend } from "@/lib/api";

export type ChatMessage = { role: "user" | "assistant"; content: string };

/** Envoie la conversation à l'assistant (le serveur ajoute le guide et les données de l'utilisateur). */
export async function askAssistant(messages: ChatMessage[]): Promise<{ reply: string } | { error: string }> {
  const clean = messages
    .filter((m) => (m.role === "user" || m.role === "assistant") && typeof m.content === "string")
    .map((m) => ({ role: m.role, content: m.content.slice(0, 2000) }));
  const result = await apiSend("POST", "assistant/", { messages: clean });
  if (!result.ok) return { error: result.error };
  return { reply: String(result.data.reply ?? "") };
}
