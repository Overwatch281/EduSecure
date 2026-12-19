import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { createEvaluation } from "./actions";

type Evaluation = {
  id: number;
  title: string;
  date: string;
  class_name: string;
  subject_name: string;
  term_label: string;
  coefficient: string;
  max_score: string;
};
type SchoolClass = { id: number; name: string };
type Subject = { id: number; name: string };

export default async function EvaluationsPage() {
  const me = await getMe();
  if (!(isStaff(me.role) || me.role === "TEACHER")) notFound();
  const [evaluations, classes, subjects] = await Promise.all([
    apiGet<Page<Evaluation>>("evaluations/?page_size=200"),
    apiGet<Page<SchoolClass>>("classes/?page_size=200"),
    apiGet<Page<Subject>>("subjects/?page_size=200"),
  ]);
  const today = new Date().toISOString().slice(0, 10);

  return (
    <>
      <h1>Évaluations</h1>
      <h2>Nouvelle évaluation</h2>
      <ActionForm action={createEvaluation} submitLabel="Créer et saisir les notes">
        <label>
          Classe
          <select name="school_class" required defaultValue="">
            <option value="" disabled>
              Choisir
            </option>
            {classes.results.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Matière
          <select name="subject" required defaultValue="">
            <option value="" disabled>
              Choisir
            </option>
            {subjects.results.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Intitulé
          <input name="title" required maxLength={150} placeholder="Devoir n°2" />
        </label>
        <label>
          Date
          <input name="date" type="date" required defaultValue={today} />
        </label>
        <label>
          Trimestre
          <select name="term" defaultValue="1">
            <option value="1">1er trimestre</option>
            <option value="2">2e trimestre</option>
            <option value="3">3e trimestre</option>
          </select>
        </label>
        <label>
          Coefficient
          <input name="coefficient" type="number" min="0.01" step="0.01" defaultValue="1" />
        </label>
        <label>
          Barème
          <input name="max_score" type="number" min="1" step="0.01" defaultValue="20" />
        </label>
      </ActionForm>

      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Classe</th>
              <th>Matière</th>
              <th>Intitulé</th>
              <th>Trimestre</th>
              <th>Coef.</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {evaluations.results.map((e) => (
              <tr key={e.id}>
                <td>{new Date(e.date).toLocaleDateString("fr-FR")}</td>
                <td>{e.class_name}</td>
                <td>{e.subject_name}</td>
                <td>{e.title}</td>
                <td>{e.term_label}</td>
                <td>{Number(e.coefficient)}</td>
                <td>
                  <Link href={`/evaluations/${e.id}`}>Saisir les notes</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
