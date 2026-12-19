"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { apiGet, apiSend, field, type ActionState, type Page } from "@/lib/api";

export async function createEvaluation(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "evaluations/", {
    school_class: Number(field(form, "school_class")),
    subject: Number(field(form, "subject")),
    title: field(form, "title"),
    date: field(form, "date"),
    term: Number(field(form, "term")),
    coefficient: field(form, "coefficient") ?? "1",
    max_score: field(form, "max_score") ?? "20",
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/evaluations");
  redirect(`/evaluations/${result.data.id}`);
}

type Grade = { id: number; student: number };

/** Enregistre la feuille de notes : crée ou met à jour la note de chaque élève rempli. */
export async function saveGradeSheet(_state: ActionState, form: FormData): Promise<ActionState> {
  const evaluation = field(form, "evaluation");
  if (!evaluation || !/^\d+$/.test(evaluation)) return { error: "Évaluation inconnue." };

  const existing = await apiGet<Page<Grade>>(`grades/?evaluation=${evaluation}&page_size=200`);
  const byStudent = new Map(existing.results.map((g) => [g.student, g.id]));
  const studentIds = form
    .getAll("student")
    .map(String)
    .filter((id) => /^\d+$/.test(id));

  const errors: string[] = [];
  let saved = 0;
  for (const studentId of studentIds) {
    const score = field(form, `score_${studentId}`);
    const isAbsent = form.get(`absent_${studentId}`) === "on";
    const comment = field(form, `comment_${studentId}`) ?? "";
    const gradeId = byStudent.get(Number(studentId));
    if (score === null && !isAbsent && !gradeId) continue; // ligne laissée vide

    const body = { evaluation: Number(evaluation), student: Number(studentId), score, is_absent: isAbsent, comment };
    const result = gradeId ? await apiSend("PATCH", `grades/${gradeId}/`, body) : await apiSend("POST", "grades/", body);
    if (result.ok) saved += 1;
    else errors.push(`${field(form, `name_${studentId}`) ?? studentId} : ${result.error}`);
  }

  revalidatePath(`/evaluations/${evaluation}`);
  if (errors.length) return { error: `${saved} note(s) enregistrée(s). Erreurs — ${errors.join(" ; ")}` };
  return { ok: true, message: `${saved} note(s) enregistrée(s).` };
}
