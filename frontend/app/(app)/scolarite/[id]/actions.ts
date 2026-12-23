"use server";

import { revalidatePath } from "next/cache";

import { apiSend, field, type ActionState } from "@/lib/api";

export async function issueCertificate(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "student");
  if (!id || !/^\d+$/.test(id)) return { error: "Élève inconnu." };
  const result = await apiSend("POST", `students/${id}/school-certificate/`);
  if (!result.ok) return { error: result.error };
  revalidatePath(`/scolarite/${id}`);
  return { ok: true, message: "Certificat délivré." };
}

export async function revokeCertificate(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "id");
  const student = field(form, "student");
  if (!id || !/^\d+$/.test(id) || !student || !/^\d+$/.test(student)) return { error: "Certificat inconnu." };
  const result = await apiSend("POST", `school-certificates/${id}/revoke/`);
  if (!result.ok) return { error: result.error };
  revalidatePath(`/scolarite/${student}`);
  return { ok: true, message: "Certificat annulé." };
}
