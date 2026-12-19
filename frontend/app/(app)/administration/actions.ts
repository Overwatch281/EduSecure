"use server";

import { revalidatePath } from "next/cache";

import { apiGet, apiSend, field, type ActionState } from "@/lib/api";

const num = (form: FormData, name: string) => (field(form, name) ? Number(field(form, name)) : null);
const id = (form: FormData) => {
  const value = field(form, "id");
  return value && /^\d+$/.test(value) ? value : null;
};

async function send(
  method: "POST" | "PATCH",
  path: string,
  body: Record<string, unknown>,
  page: string,
  message: string,
): Promise<ActionState> {
  const result = await apiSend(method, path, body);
  if (!result.ok) return { error: result.error };
  revalidatePath(page);
  return { ok: true, message };
}

// --- Comptes ---------------------------------------------------------------

export async function createUser(_s: ActionState, form: FormData): Promise<ActionState> {
  return send(
    "POST",
    "users/",
    {
      username: field(form, "username"),
      first_name: field(form, "first_name") ?? "",
      last_name: field(form, "last_name") ?? "",
      email: field(form, "email") ?? "",
      phone: field(form, "phone") ?? "",
      role: field(form, "role"),
      password: field(form, "password"),
    },
    "/administration/comptes",
    "Compte créé.",
  );
}

export async function setUserActive(_s: ActionState, form: FormData): Promise<ActionState> {
  const userId = id(form);
  if (!userId) return { error: "Compte inconnu." };
  const active = field(form, "active") === "true";
  return send("PATCH", `users/${userId}/`, { is_active: active }, "/administration/comptes", active ? "Réactivé." : "Désactivé.");
}

export async function unlockUser(_s: ActionState, form: FormData): Promise<ActionState> {
  const userId = id(form);
  if (!userId) return { error: "Compte inconnu." };
  return send("POST", `users/${userId}/unlock/`, {}, "/administration/comptes", "Déverrouillé.");
}

/** Pour un utilisateur qui a perdu son téléphone. */
export async function resetTwoFactor(_s: ActionState, form: FormData): Promise<ActionState> {
  const userId = id(form);
  if (!userId) return { error: "Compte inconnu." };
  return send("POST", `users/${userId}/reset-2fa/`, {}, "/administration/comptes", "2FA retirée.");
}

export async function resetPassword(_s: ActionState, form: FormData): Promise<ActionState> {
  const userId = id(form);
  if (!userId) return { error: "Compte inconnu." };
  return send(
    "PATCH",
    `users/${userId}/`,
    { password: field(form, "password") },
    "/administration/comptes",
    "Mot de passe changé.",
  );
}

// --- Structure -------------------------------------------------------------

export async function createSchoolYear(_s: ActionState, form: FormData): Promise<ActionState> {
  return send(
    "POST",
    "school-years/",
    {
      label: field(form, "label"),
      start_date: field(form, "start_date"),
      end_date: field(form, "end_date"),
      is_current: form.get("is_current") === "on",
    },
    "/administration/structure",
    "Année créée.",
  );
}

export async function createDepartment(_s: ActionState, form: FormData): Promise<ActionState> {
  return send(
    "POST",
    "departments/",
    { name: field(form, "name"), code: field(form, "code") },
    "/administration/structure",
    "Département créé.",
  );
}

export async function createProgram(_s: ActionState, form: FormData): Promise<ActionState> {
  return send(
    "POST",
    "programs/",
    {
      name: field(form, "name"),
      code: field(form, "code"),
      cycle: field(form, "cycle"),
      department: num(form, "department"),
      duration_years: num(form, "duration_years"),
      responsible: num(form, "responsible"),
    },
    "/administration/structure",
    "Formation créée.",
  );
}

export async function createClass(_s: ActionState, form: FormData): Promise<ActionState> {
  return send(
    "POST",
    "classes/",
    {
      name: field(form, "name"),
      level: field(form, "level"),
      school_year: num(form, "school_year"),
      program: num(form, "program"),
      capacity: num(form, "capacity"),
      main_teacher: num(form, "main_teacher"),
      teachers: num(form, "main_teacher") ? [num(form, "main_teacher")] : [],
    },
    "/administration/structure",
    "Classe créée.",
  );
}

export async function createSubject(_s: ActionState, form: FormData): Promise<ActionState> {
  return send(
    "POST",
    "subjects/",
    { name: field(form, "name"), code: field(form, "code"), credits: num(form, "credits") },
    "/administration/structure",
    "Matière créée.",
  );
}

// --- Enseignants -----------------------------------------------------------

export async function createTeacherProfile(_s: ActionState, form: FormData): Promise<ActionState> {
  return send(
    "POST",
    "teachers/",
    { user: num(form, "user"), staff_number: field(form, "staff_number"), subjects: field(form, "subjects") ?? "" },
    "/administration/enseignants",
    "Fiche enseignant créée.",
  );
}

export async function assignTeacher(_s: ActionState, form: FormData): Promise<ActionState> {
  const classId = field(form, "school_class");
  const teacher = num(form, "teacher");
  if (!classId || !/^\d+$/.test(classId) || !teacher) return { error: "Choisissez une classe et un enseignant." };
  const current = await apiGet<{ teachers: number[] }>(`classes/${classId}/`);
  if (current.teachers.includes(teacher)) return { error: "Cet enseignant est déjà affecté à cette classe." };
  return send(
    "PATCH",
    `classes/${classId}/`,
    { teachers: [...current.teachers, teacher] },
    "/administration/enseignants",
    "Enseignant affecté.",
  );
}
