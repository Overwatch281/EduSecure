import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { assignTeacher, createTeacherProfile } from "../actions";

type Teacher = {
  id: number;
  user: number;
  full_name: string;
  staff_number: string;
  subjects: string;
};
type User = {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  is_active: boolean;
};
type SchoolClass = {
  id: number;
  name: string;
  school_year_label: string;
  teachers: number[];
  main_teacher: number | null;
};

export default async function TeachersPage() {
  const me = await getMe();
  if (!isStaff(me.role)) notFound();
  const [teachers, users, classes] = await Promise.all([
    apiGet<Page<Teacher>>("teachers/?page_size=200"),
    apiGet<Page<User>>("users/?role=TEACHER&page_size=200"),
    apiGet<Page<SchoolClass>>("classes/?page_size=200"),
  ]);
  const withProfile = new Set(teachers.results.map((t) => t.user));
  const withoutProfile = users.results.filter((u) => u.is_active && !withProfile.has(u.id));
  const classesOf = (teacherId: number) =>
    classes.results
      .filter((c) => c.teachers.includes(teacherId) || c.main_teacher === teacherId)
      .map((c) => (c.main_teacher === teacherId ? `${c.name} (principal)` : c.name));

  return (
    <>
      <h1>Enseignants</h1>

      <h2>Créer une fiche enseignant</h2>
      {withoutProfile.length === 0 ? (
        <p className="muted">
          Tous les comptes « Enseignant » ont déjà une fiche. Créez d&apos;abord un compte dans Comptes utilisateurs.
        </p>
      ) : (
        <ActionForm action={createTeacherProfile} submitLabel="Créer la fiche">
          <label>
            Compte
            <select name="user" required defaultValue="">
              <option value="" disabled>
                Choisir
              </option>
              {withoutProfile.map((u) => (
                <option key={u.id} value={u.id}>
                  {u.first_name} {u.last_name} ({u.username})
                </option>
              ))}
            </select>
          </label>
          <label>
            Matricule
            <input name="staff_number" required maxLength={30} />
          </label>
          <label>
            Matières enseignées
            <input name="subjects" maxLength={255} placeholder="Mathématiques, Physique" />
          </label>
        </ActionForm>
      )}

      <h2>Affecter un enseignant à une classe</h2>
      <ActionForm action={assignTeacher} submitLabel="Affecter">
        <label>
          Enseignant
          <select name="teacher" required defaultValue="">
            <option value="" disabled>
              Choisir
            </option>
            {teachers.results.map((t) => (
              <option key={t.id} value={t.id}>
                {t.full_name || t.staff_number}
              </option>
            ))}
          </select>
        </label>
        <label>
          Classe
          <select name="school_class" required defaultValue="">
            <option value="" disabled>
              Choisir
            </option>
            {classes.results.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} ({c.school_year_label})
              </option>
            ))}
          </select>
        </label>
      </ActionForm>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Nom</th>
              <th>Matricule</th>
              <th>Matières</th>
              <th>Classes</th>
            </tr>
          </thead>
          <tbody>
            {teachers.results.map((t) => (
              <tr key={t.id}>
                <td>{t.full_name || "—"}</td>
                <td>{t.staff_number}</td>
                <td>{t.subjects || "—"}</td>
                <td>{classesOf(t.id).join(", ") || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
