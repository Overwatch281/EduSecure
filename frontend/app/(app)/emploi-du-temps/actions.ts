"use server";

import { revalidatePath } from "next/cache";

import { apiSend, field, type ActionState } from "@/lib/api";

export async function createSlot(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "timetable/", {
    school_class: Number(field(form, "school_class")),
    subject: Number(field(form, "subject")),
    teacher: field(form, "teacher") ? Number(field(form, "teacher")) : null,
    weekday: Number(field(form, "weekday")),
    start_time: field(form, "start_time"),
    end_time: field(form, "end_time"),
    room: field(form, "room") ?? "",
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/emploi-du-temps");
  return { ok: true, message: "Créneau ajouté." };
}

export async function deleteSlot(_state: ActionState, form: FormData): Promise<ActionState> {
  const id = field(form, "id");
  if (!id || !/^\d+$/.test(id)) return { error: "Créneau inconnu." };
  const result = await apiSend("DELETE", `timetable/${id}/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/emploi-du-temps");
  return { ok: true };
}
