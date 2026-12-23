import { apiGet, type Page } from "@/lib/api";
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
  const data = await apiGet<Page<Grade>>(`grades/?term=${safeTerm}`);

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
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Élève</th>
              <th>Matière</th>
              <th>Évaluation</th>
              <th>Note</th>
              <th>Appréciation</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((g) => (
              <tr key={g.id}>
                <td className="nowrap">{new Date(g.date).toLocaleDateString("fr-FR")}</td>
                <td className="nowrap">{g.student_name}</td>
                <td>{g.subject_name}</td>
                <td>{g.evaluation_title}</td>
                <td>
                  <span className={`grade-chip ${g.is_absent ? "grade-none" : gradeTone(g.score, g.max_score)}`}>
                    {g.is_absent
                      ? "Absent"
                      : `${Number(g.score).toLocaleString("fr-FR")}\u00a0/\u00a0${Number(g.max_score).toLocaleString("fr-FR")}`}
                  </span>
                </td>
                <td>{g.comment || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
