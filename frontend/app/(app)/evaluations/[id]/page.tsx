import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, ApiError, type Page } from "@/lib/api";

import { saveGradeSheet } from "../actions";

type Evaluation = {
  id: number;
  title: string;
  date: string;
  school_class: number;
  class_name: string;
  subject_name: string;
  term_label: string;
  max_score: string;
};
type Student = {
  id: number;
  first_name: string;
  last_name: string;
  is_active: boolean;
};
type Grade = {
  id: number;
  student: number;
  score: string | null;
  is_absent: boolean;
  comment: string;
};

export default async function GradeSheetPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();

  let evaluation: Evaluation;
  try {
    evaluation = await apiGet<Evaluation>(`evaluations/${id}/`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }
  const [students, grades] = await Promise.all([
    apiGet<Page<Student>>(`students/?school_class=${evaluation.school_class}&page_size=200`),
    apiGet<Page<Grade>>(`grades/?evaluation=${id}&page_size=200`),
  ]);
  const byStudent = new Map(grades.results.map((g) => [g.student, g]));
  const max = Number(evaluation.max_score);

  return (
    <>
      <p>
        <Link href="/evaluations">← Évaluations</Link>
      </p>
      <h1>
        {evaluation.title} – {evaluation.subject_name}
      </h1>
      <p className="muted">
        {evaluation.class_name} · {new Date(evaluation.date).toLocaleDateString("fr-FR")} · {evaluation.term_label} ·
        notes sur {max}
      </p>

      <ActionForm action={saveGradeSheet} submitLabel="Enregistrer les notes" className="sheet" resetOnSuccess={false}>
        <input type="hidden" name="evaluation" value={evaluation.id} />
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Élève</th>
                <th>Note / {max}</th>
                <th>Absent</th>
                <th>Appréciation</th>
              </tr>
            </thead>
            <tbody>
              {students.results
                .filter((s) => s.is_active)
                .map((s) => {
                  const grade = byStudent.get(s.id);
                  const name = `${s.last_name.toUpperCase()} ${s.first_name}`;
                  return (
                    <tr key={s.id}>
                      <td>
                        {name}
                        <input type="hidden" name="student" value={s.id} />
                        <input type="hidden" name={`name_${s.id}`} value={name} />
                      </td>
                      <td>
                        <input
                          type="number"
                          name={`score_${s.id}`}
                          min="0"
                          max={max}
                          step="0.25"
                          defaultValue={grade?.score ?? ""}
                          aria-label={`Note de ${name}`}
                        />
                      </td>
                      <td>
                        <input
                          type="checkbox"
                          name={`absent_${s.id}`}
                          defaultChecked={grade?.is_absent ?? false}
                          aria-label={`${name} absent`}
                        />
                      </td>
                      <td>
                        <input
                          type="text"
                          name={`comment_${s.id}`}
                          maxLength={255}
                          defaultValue={grade?.comment ?? ""}
                          aria-label={`Appréciation pour ${name}`}
                        />
                      </td>
                    </tr>
                  );
                })}
            </tbody>
          </table>
        </div>
      </ActionForm>
    </>
  );
}
