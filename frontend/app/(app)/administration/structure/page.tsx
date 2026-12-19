import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { createClass, createDepartment, createProgram, createSchoolYear, createSubject } from "../actions";

type Year = {
  id: number;
  label: string;
  start_date: string;
  end_date: string;
  is_current: boolean;
};
type Department = { id: number; name: string; code: string };
type Program = {
  id: number;
  name: string;
  code: string;
  cycle_label: string;
  department_name: string | null;
  duration_years: number | null;
  class_count: number;
};
type SchoolClass = {
  id: number;
  name: string;
  level: string;
  school_year_label: string;
  program_name: string | null;
  capacity: number | null;
  student_count: number;
};
type Subject = {
  id: number;
  name: string;
  code: string;
  credits: number | null;
};
type Teacher = { id: number; full_name: string };

const CYCLES = [
  ["PRIMARY", "Primaire"],
  ["MIDDLE", "Collège"],
  ["HIGH", "Lycée"],
  ["BACHELOR", "Licence"],
  ["MASTER", "Master"],
  ["VOCATIONAL", "Formation professionnelle"],
  ["OTHER", "Autre"],
];

export default async function StructurePage() {
  const me = await getMe();
  if (!isStaff(me.role)) notFound();
  const [years, departments, programs, classes, subjects, teachers] = await Promise.all([
    apiGet<Page<Year>>("school-years/?page_size=200"),
    apiGet<Page<Department>>("departments/?page_size=200"),
    apiGet<Page<Program>>("programs/?page_size=200"),
    apiGet<Page<SchoolClass>>("classes/?page_size=200"),
    apiGet<Page<Subject>>("subjects/?page_size=200"),
    apiGet<Page<Teacher>>("teachers/?page_size=200"),
  ]);
  const currentYear = years.results.find((y) => y.is_current)?.id ?? years.results[0]?.id ?? "";

  return (
    <>
      <h1>Formations et classes</h1>
      <p className="muted">Établissement → Département → Formation → Classe, avec les matières et leurs crédits.</p>

      <section className="admin-section">
        <h2>Années scolaires</h2>
        <p className="muted">
          {years.results.map((y) => `${y.label}${y.is_current ? " (en cours)" : ""}`).join(" · ") || "Aucune"}
        </p>
        <ActionForm action={createSchoolYear} submitLabel="Créer l'année">
          <label>
            Libellé
            <input name="label" required maxLength={20} placeholder="2027-2028" />
          </label>
          <label>
            Début
            <input name="start_date" type="date" required />
          </label>
          <label>
            Fin
            <input name="end_date" type="date" required />
          </label>
          <label
            style={{
              flexDirection: "row",
              alignItems: "center",
              gap: "0.5rem",
            }}
          >
            <input type="checkbox" name="is_current" />
            Année en cours
          </label>
        </ActionForm>
      </section>

      <section className="admin-section">
        <h2>Départements</h2>
        <p className="muted">{departments.results.map((d) => `${d.name} (${d.code})`).join(" · ") || "Aucun"}</p>
        <ActionForm action={createDepartment} submitLabel="Créer le département">
          <label>
            Nom
            <input name="name" required maxLength={150} placeholder="Sciences et technologies" />
          </label>
          <label>
            Code
            <input name="code" required maxLength={20} placeholder="SCI" />
          </label>
        </ActionForm>
      </section>

      <section className="admin-section">
        <h2>Formations</h2>
        <ActionForm action={createProgram} submitLabel="Créer la formation">
          <label>
            Nom
            <input name="name" required maxLength={150} placeholder="Licence Informatique" />
          </label>
          <label>
            Code
            <input name="code" required maxLength={20} placeholder="L-INFO" />
          </label>
          <label>
            Cycle
            <select name="cycle" defaultValue="OTHER">
              {CYCLES.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Département
            <select name="department" defaultValue="">
              <option value="">—</option>
              {departments.results.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Durée (années)
            <input name="duration_years" type="number" min="1" max="10" />
          </label>
          <label>
            Responsable
            <select name="responsible" defaultValue="">
              <option value="">—</option>
              {teachers.results.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.full_name}
                </option>
              ))}
            </select>
          </label>
        </ActionForm>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Formation</th>
                <th>Code</th>
                <th>Cycle</th>
                <th>Département</th>
                <th>Durée</th>
                <th>Classes</th>
              </tr>
            </thead>
            <tbody>
              {programs.results.map((p) => (
                <tr key={p.id}>
                  <td>{p.name}</td>
                  <td>{p.code}</td>
                  <td>{p.cycle_label}</td>
                  <td>{p.department_name ?? "—"}</td>
                  <td>{p.duration_years ? `${p.duration_years} an(s)` : "—"}</td>
                  <td>{p.class_count}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="admin-section">
        <h2>Classes</h2>
        <ActionForm action={createClass} submitLabel="Créer la classe">
          <label>
            Nom
            <input name="name" required maxLength={50} placeholder="6e C" />
          </label>
          <label>
            Niveau
            <input name="level" required maxLength={50} placeholder="6e" />
          </label>
          <label>
            Année
            <select name="school_year" required defaultValue={currentYear}>
              {years.results.map((y) => (
                <option key={y.id} value={y.id}>
                  {y.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            Formation
            <select name="program" defaultValue="">
              <option value="">—</option>
              {programs.results.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Effectif maximal
            <input name="capacity" type="number" min="1" />
          </label>
          <label>
            Professeur principal
            <select name="main_teacher" defaultValue="">
              <option value="">—</option>
              {teachers.results.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.full_name}
                </option>
              ))}
            </select>
          </label>
        </ActionForm>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Classe</th>
                <th>Niveau</th>
                <th>Année</th>
                <th>Formation</th>
                <th>Effectif</th>
              </tr>
            </thead>
            <tbody>
              {classes.results.map((c) => (
                <tr key={c.id}>
                  <td>{c.name}</td>
                  <td>{c.level}</td>
                  <td>{c.school_year_label}</td>
                  <td>{c.program_name ?? "—"}</td>
                  <td>
                    {c.student_count}
                    {c.capacity ? ` / ${c.capacity}` : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="admin-section">
        <h2>Matières</h2>
        <p className="muted">
          {subjects.results.map((s) => `${s.name}${s.credits ? ` (${s.credits} crédits)` : ""}`).join(" · ") ||
            "Aucune"}
        </p>
        <ActionForm action={createSubject} submitLabel="Créer la matière">
          <label>
            Nom
            <input name="name" required maxLength={100} placeholder="Mathématiques" />
          </label>
          <label>
            Code
            <input name="code" required maxLength={20} placeholder="MATH" />
          </label>
          <label>
            Crédits
            <input name="credits" type="number" min="0" max="60" />
          </label>
        </ActionForm>
      </section>
    </>
  );
}
