"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { apiSend, field, type ActionState } from "@/lib/api";

export async function createStudent(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "students/", {
    registration_number: field(form, "registration_number"),
    first_name: field(form, "first_name"),
    last_name: field(form, "last_name"),
    birth_date: field(form, "birth_date"),
    sex: field(form, "sex"),
    school_class: field(form, "school_class") ? Number(field(form, "school_class")) : null,
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/eleves");
  redirect("/eleves");
}
