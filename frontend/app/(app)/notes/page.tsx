import { apiGet, getMe, type Page } from "@/lib/api";
import { gradeTone } from "@/lib/courses";

type Grade = {
  id: number;
  student_name: string;
  evaluation_title: string;
  subject_name: string;
  date: string;
  score: string | null;
  max_score: string;
  is_absent: boolean;
  comment: string;
};

const TERMS = [
  { value: "1", label: "1er trimestre" },
  { value: "2", label: "2e trimestre" },
  { value: "3", label: "3e trimestre" },
];

export default async function GradesPage({ searchParams }: { searchParams: Promise<{ term?: string }> }) {
  const { term = "1" } = await searchParams;
  const safeTerm = TERMS.some((t) => t.value === term) ? term : "1";
  const [me, data] = await Promise.all([getMe(), apiGet<Page<Grade>>(`grades/?term=${safeTerm}`)]);
  // Un élève ne voit que ses propres notes : la colonne « Élève » répéterait son nom.
  const showStudent = me.role !== "STUDENT";

  return (
    <>
      <h1>Notes</h1>
      <form className="search">
        <select name="term" defaultValue={safeTerm} aria-label="Trimestre">
          {TERMS.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </select>
        <button type="submit">Afficher</button>
      </form>
      <p className="muted">{data.count} note(s)</p>
      <div className="table-wrap">
        <table className="grades-table">
          <thead>
            <tr>
              <th>Date</th>
              {showStudent && <th>Élève</th>}
              <th>Matière</th>
              <th>Évaluation</th>
              <th>Note</th>
              <th>Appréciation</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((g) => (
              <tr key={g.id}>
                <td className="nowrap" data-label="Date">
                  {new Date(g.date).toLocaleDateString("fr-FR")}
                </td>
                {showStudent && (
                  <td className="nowrap g-student" data-label="Élève">
                    {g.student_name}
                  </td>
                )}
                <td data-label="Matière">{g.subject_name}</td>
                <td className="g-eval" data-label="Évaluation">
                  {g.evaluation_title}
                </td>
                <td className="g-score" data-label="Note">
                  <span className={`grade-chip ${g.is_absent ? "grade-none" : gradeTone(g.score, g.max_score)}`}>
                    {g.is_absent
                      ? "Absent"
                      : `${Number(g.score).toLocaleString("fr-FR")}\u00a0/\u00a0${Number(g.max_score).toLocaleString("fr-FR")}`}
                  </span>
                </td>
                <td className={g.comment ? "g-comment" : "g-comment g-empty"} data-label="Appréciation">
                  {g.comment || "—"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
