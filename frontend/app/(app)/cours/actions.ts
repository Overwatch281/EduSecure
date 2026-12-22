"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { apiSend, apiUpload, field, type ActionState } from "@/lib/api";

const MAX_BYTES = 50 * 1024 * 1024;

function id(form: FormData, name = "id") {
  const value = field(form, name);
  return value && /^\d+$/.test(value) ? value : null;
}

function done(message?: string): ActionState {
  revalidatePath("/cours", "layout");
  return { ok: true, message };
}

export async function createCourse(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "courses/", {
    school_class: Number(field(form, "school_class")),
    subject: Number(field(form, "subject")),
    title: field(form, "title") ?? "",
    summary: field(form, "summary") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return done("Cours créé. Ajoutez des chapitres puis publiez-le.");
}

export async function updateCourse(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form);
  if (!course) return { error: "Cours inconnu." };
  const result = await apiSend("PATCH", `courses/${course}/`, {
    title: field(form, "title") ?? "",
    summary: field(form, "summary") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return done("Cours enregistré.");
}

export async function setCoursePublished(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form);
  if (!course) return { error: "Cours inconnu." };
  const result = await apiSend("PATCH", `courses/${course}/`, { is_published: field(form, "published") === "true" });
  if (!result.ok) return { error: result.error };
  return done();
}

export async function createSection(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form, "course");
  if (!course) return { error: "Cours inconnu." };
  const result = await apiSend("POST", "course-sections/", {
    course: Number(course),
    title: field(form, "title") ?? "",
    summary: field(form, "summary") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return done("Chapitre ajouté.");
}

export async function setSectionVisible(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form);
  if (!section) return { error: "Chapitre inconnu." };
  const result = await apiSend("PATCH", `course-sections/${section}/`, {
    is_visible: field(form, "visible") === "true",
  });
  return result.ok ? done() : { error: result.error };
}

export async function deleteSection(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form);
  if (!section) return { error: "Chapitre inconnu." };
  const result = await apiSend("DELETE", `course-sections/${section}/`);
  return result.ok ? done() : { error: result.error };
}

export async function moveSection(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form);
  if (!section) return { error: "Chapitre inconnu." };
  const result = await apiSend("POST", `course-sections/${section}/move/`, { direction: field(form, "direction") });
  return result.ok ? done() : { error: result.error };
}

export async function createResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form, "section");
  if (!section) return { error: "Chapitre inconnu." };
  const kind = field(form, "kind") ?? "";
  const body = new FormData();
  body.set("section", section);
  body.set("kind", kind);
  body.set("title", field(form, "title") ?? "");
  body.set("description", field(form, "description") ?? "");
  if (kind === "LINK") body.set("url", field(form, "url") ?? "");
  if (kind === "PAGE") body.set("body", field(form, "body") ?? "");
  if (kind === "FILE") {
    const file = form.get("file");
    if (!(file instanceof File) || file.size === 0) return { error: "Choisissez un fichier." };
    if (file.size > MAX_BYTES) return { error: "Fichier trop volumineux (maximum 50 Mo)." };
    body.set("file", file, file.name);
  }
  const result = await apiUpload("course-resources/", body);
  if (!result.ok) return { error: result.error };
  return done("Ressource ajoutée.");
}

export async function setResourceVisible(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("PATCH", `course-resources/${resource}/`, {
    is_visible: field(form, "visible") === "true",
  });
  return result.ok ? done() : { error: result.error };
}

export async function deleteResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("DELETE", `course-resources/${resource}/`);
  return result.ok ? done() : { error: result.error };
}

export async function moveResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("POST", `course-resources/${resource}/move/`, { direction: field(form, "direction") });
  return result.ok ? done() : { error: result.error };
}

export async function completeResource(_state: ActionState, form: FormData): Promise<ActionState> {
  const resource = id(form);
  if (!resource) return { error: "Ressource inconnue." };
  const result = await apiSend("POST", `course-resources/${resource}/complete/`, {
    done: field(form, "done") === "true",
  });
  return result.ok ? done() : { error: result.error };
}

export async function createAssignment(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form, "section");
  if (!section) return { error: "Chapitre inconnu." };
  const due = field(form, "due_at");
  if (!due) return { error: "Indiquez la date limite." };
  const counts = form.get("counts_in_grades") === "on";
  const result = await apiSend("POST", "assignments/", {
    section: Number(section),
    title: field(form, "title") ?? "",
    instructions: field(form, "instructions") ?? "",
    due_at: due,
    max_score: field(form, "max_score") ?? "20",
    allow_late: form.get("allow_late") === "on",
    counts_in_grades: counts,
    ...(counts ? { term: Number(field(form, "term") ?? 1), coefficient: field(form, "coefficient") ?? "1" } : {}),
  });
  if (!result.ok) return { error: result.error };
  return done("Devoir créé. Les élèves sont prévenus.");
}

export async function setAssignmentVisible(_state: ActionState, form: FormData): Promise<ActionState> {
  const assignment = id(form);
  if (!assignment) return { error: "Devoir inconnu." };
  const result = await apiSend("PATCH", `assignments/${assignment}/`, {
    is_visible: field(form, "visible") === "true",
  });
  return result.ok ? done() : { error: result.error };
}

export async function deleteAssignment(_state: ActionState, form: FormData): Promise<ActionState> {
  const assignment = id(form);
  if (!assignment) return { error: "Devoir inconnu." };
  const result = await apiSend("DELETE", `assignments/${assignment}/`);
  return result.ok ? done() : { error: result.error };
}

export async function submitAssignment(_state: ActionState, form: FormData): Promise<ActionState> {
  const assignment = id(form, "assignment");
  if (!assignment) return { error: "Devoir inconnu." };
  const body = new FormData();
  body.set("assignment", assignment);
  body.set("text", field(form, "text") ?? "");
  if (form.get("remove_file") === "on") body.set("remove_file", "true");
  const file = form.get("file");
  if (file instanceof File && file.size > 0) {
    if (file.size > MAX_BYTES) return { error: "Fichier trop volumineux (maximum 50 Mo)." };
    body.set("file", file, file.name);
  }
  const result = await apiUpload("submissions/", body);
  if (!result.ok) return { error: result.error };
  return done("Devoir rendu. Vous pouvez le modifier jusqu'à sa correction.");
}

export async function gradeSubmission(_state: ActionState, form: FormData): Promise<ActionState> {
  const submission = id(form);
  if (!submission) return { error: "Copie inconnue." };
  const result = await apiSend("POST", `submissions/${submission}/grade/`, {
    score: field(form, "score") ?? "",
    feedback: field(form, "feedback") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return done("Correction enregistrée.");
}

export async function createQuiz(_state: ActionState, form: FormData): Promise<ActionState> {
  const section = id(form, "section");
  if (!section) return { error: "Chapitre inconnu." };
  const counts = form.get("counts_in_grades") === "on";
  const limit = field(form, "time_limit_minutes");
  const result = await apiSend("POST", "quizzes/", {
    section: Number(section),
    title: field(form, "title") ?? "",
    description: field(form, "description") ?? "",
    opens_at: field(form, "opens_at"),
    closes_at: field(form, "closes_at"),
    time_limit_minutes: limit ? Number(limit) : null,
    max_attempts: Number(field(form, "max_attempts") ?? 1),
    shuffle_questions: form.get("shuffle_questions") === "on",
    show_answers: form.get("show_answers") === "on",
    max_score: field(form, "max_score") ?? "20",
    is_visible: false,
    counts_in_grades: counts,
    ...(counts ? { term: Number(field(form, "term") ?? 1), coefficient: field(form, "coefficient") ?? "1" } : {}),
  });
  if (!result.ok) return { error: result.error };
  redirect(`/cours/${id(form, "course") ?? ""}/quiz/${result.data.id}`);
}

export async function setQuizVisible(_state: ActionState, form: FormData): Promise<ActionState> {
  const quiz = id(form);
  if (!quiz) return { error: "Quiz inconnu." };
  const result = await apiSend("PATCH", `quizzes/${quiz}/`, { is_visible: field(form, "visible") === "true" });
  return result.ok ? done() : { error: result.error };
}

export async function deleteQuiz(_state: ActionState, form: FormData): Promise<ActionState> {
  const quiz = id(form);
  if (!quiz) return { error: "Quiz inconnu." };
  const result = await apiSend("DELETE", `quizzes/${quiz}/`);
  if (!result.ok) return { error: result.error };
  redirect(`/cours/${id(form, "course") ?? ""}`);
}

export async function createQuestion(_state: ActionState, form: FormData): Promise<ActionState> {
  const quiz = id(form, "quiz");
  if (!quiz) return { error: "Quiz inconnu." };
  const kind = field(form, "kind") ?? "SINGLE";
  const body: Record<string, unknown> = {
    quiz: Number(quiz),
    kind,
    text: field(form, "text") ?? "",
    points: field(form, "points") ?? "1",
    explanation: field(form, "explanation") ?? "",
  };
  if (kind === "TRUE_FALSE") body.answer = field(form, "answer") === "true";
  else if (kind === "SHORT")
    body.choices = (field(form, "accepted") ?? "")
      .split("\n")
      .map((t) => t.trim())
      .filter(Boolean)
      .map((text) => ({ text, is_correct: true }));
  else {
    const correct = form.getAll("correct").map(String);
    body.choices = [0, 1, 2, 3, 4, 5]
      .map((i) => ({ text: field(form, `choice_${i}`) ?? "", is_correct: correct.includes(String(i)) }))
      .filter((c) => c.text);
  }
  const result = await apiSend("POST", "quiz-questions/", body);
  if (!result.ok) return { error: result.error };
  return done("Question ajoutée.");
}

export async function deleteQuestion(_state: ActionState, form: FormData): Promise<ActionState> {
  const question = id(form);
  if (!question) return { error: "Question inconnue." };
  const result = await apiSend("DELETE", `quiz-questions/${question}/`);
  return result.ok ? done() : { error: result.error };
}

export async function startQuiz(_state: ActionState, form: FormData): Promise<ActionState> {
  const quiz = id(form, "quiz");
  if (!quiz) return { error: "Quiz inconnu." };
  const result = await apiSend("POST", `quizzes/${quiz}/start/`);
  if (!result.ok) return { error: result.error };
  redirect(`/cours/${id(form, "course") ?? ""}/quiz/${quiz}/tentative/${result.data.id}`);
}

function parseAnswers(form: FormData) {
  try {
    const value = JSON.parse(String(form.get("answers") ?? "{}"));
    return value && typeof value === "object" && !Array.isArray(value) ? value : {};
  } catch {
    return {};
  }
}

export async function autosaveAttempt(_state: ActionState, form: FormData): Promise<ActionState> {
  const attempt = id(form, "attempt");
  if (!attempt) return { error: "Tentative inconnue." };
  const result = await apiSend("POST", `quiz-attempts/${attempt}/autosave/`, { answers: parseAnswers(form) });
  return result.ok ? { ok: true } : { error: result.error };
}

export async function submitAttempt(_state: ActionState, form: FormData): Promise<ActionState> {
  const attempt = id(form, "attempt");
  if (!attempt) return { error: "Tentative inconnue." };
  const result = await apiSend("POST", `quiz-attempts/${attempt}/submit/`, { answers: parseAnswers(form) });
  revalidatePath("/cours", "layout");
  if (!result.ok) return { error: result.error };
  return { ok: true };
}

export async function createBadge(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form, "course");
  if (!course) return { error: "Cours inconnu." };
  const criterion = field(form, "criterion") ?? "COMPLETION";
  const result = await apiSend("POST", "badges/", {
    course: Number(course),
    name: field(form, "name") ?? "",
    description: field(form, "description") ?? "",
    icon: field(form, "icon") ?? "star",
    criterion,
    threshold: criterion === "AVERAGE" ? (field(form, "threshold") ?? "").replace(",", ".") || null : null,
    is_certificate: form.get("is_certificate") === "on",
  });
  if (!result.ok) return { error: result.error };
  return done("Badge créé. Les élèves qui le méritent déjà l'ont reçu.");
}

export async function deleteBadge(_state: ActionState, form: FormData): Promise<ActionState> {
  const badge = id(form);
  if (!badge) return { error: "Badge inconnu." };
  const result = await apiSend("DELETE", `badges/${badge}/`);
  return result.ok ? done() : { error: result.error };
}

export async function grantBadge(_state: ActionState, form: FormData): Promise<ActionState> {
  const badge = id(form);
  const student = id(form, "student");
  if (!badge || !student) return { error: "Choisissez un élève." };
  const result = await apiSend("POST", `badges/${badge}/grant/`, { student: Number(student) });
  return result.ok ? done("Badge attribué.") : { error: result.error };
}

export async function revokeBadge(_state: ActionState, form: FormData): Promise<ActionState> {
  const badge = id(form);
  const student = id(form, "student");
  if (!badge || !student) return { error: "Élève inconnu." };
  const result = await apiSend("POST", `badges/${badge}/revoke/`, { student: Number(student) });
  return result.ok ? done() : { error: result.error };
}

export async function importCourse(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form, "course");
  if (!course) return { error: "Cours inconnu." };
  const archive = form.get("archive");
  if (!(archive instanceof File) || archive.size === 0) return { error: "Choisissez une archive de cours (.zip)." };
  if (archive.size > MAX_BYTES) return { error: "Archive trop volumineuse (50 Mo au plus)." };
  const upload = new FormData();
  upload.append("archive", archive, archive.name);
  const result = await apiUpload(`courses/${course}/import/`, upload);
  if (!result.ok) return { error: result.error };
  return done(importSummary(result.data));
}

export async function copyCourse(_state: ActionState, form: FormData): Promise<ActionState> {
  const course = id(form, "course");
  const source = id(form, "source");
  if (!course || !source) return { error: "Choisissez le cours à copier." };
  const result = await apiSend("POST", `courses/${course}/copy-from/`, { source: Number(source) });
  if (!result.ok) return { error: result.error };
  return done(importSummary(result.data));
}

function importSummary(data: Record<string, unknown>): string {
  const n = (key: string) => Number(data[key] ?? 0);
  if (["sections", "resources", "assignments", "quizzes", "badges"].every((k) => n(k) === 0)) {
    return "Rien à ajouter : le cours source est vide.";
  }
  return (
    `Ajouté : ${n("sections")} chapitre(s), ${n("resources")} ressource(s), ${n("assignments")} devoir(s), ` +
    `${n("quizzes")} quiz (${n("questions")} questions), ${n("badges")} badge(s). ` +
    "Les devoirs et quiz importés sont masqués : vérifiez leurs dates avant de les ouvrir."
  );
}
