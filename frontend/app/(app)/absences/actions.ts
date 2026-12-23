"use server";

import { revalidatePath } from "next/cache";

import { apiSend, field, type ActionState } from "@/lib/api";

export async function recordAbsence(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "absences/", {
    student: Number(field(form, "student")),
    date: field(form, "date"),
    kind: field(form, "kind") ?? "ABSENCE",
    period: field(form, "period") ?? "",
    subject: field(form, "subject") ? Number(field(form, "subject")) : null,
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/absences");
  return { ok: true, message: "Enregistré." };
}

export async function justifyAbsence(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "id");
  if (!id || !/^\d+$/.test(id)) return { error: "Absence inconnue." };
  const reason = field(form, "reason");
  if (!reason) return { error: "Indiquez un motif." };
  const result = await apiSend("PATCH", `absences/${id}/`, { is_justified: true, reason });
  if (!result.ok) return { error: result.error };
  revalidatePath("/absences");
  return { ok: true, message: "Absence justifiée." };
}

export async function deleteAbsence(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "id");
  if (!id || !/^\d+$/.test(id)) return { error: "Absence inconnue." };
  const result = await apiSend("DELETE", `absences/${id}/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/absences");
  return { ok: true };
}
