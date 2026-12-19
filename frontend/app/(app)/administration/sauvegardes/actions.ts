"use server";

import { revalidatePath } from "next/cache";

import { apiSend, type ActionState } from "@/lib/api";

export async function createBackup(): Promise<ActionState> {
  const result = await apiSend("POST", "backups/");
  if (!result.ok) return { error: result.error };
  revalidatePath("/administration/sauvegardes");
  return { ok: true, message: `Sauvegarde créée : ${String(result.data.name)}` };
}
