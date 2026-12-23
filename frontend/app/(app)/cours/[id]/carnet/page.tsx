import { Download } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ApiError, apiGet } from "@/lib/api";
import { fmtScore, type Course } from "@/lib/courses";

type Gradebook = {
  columns: {
    key: string;
    kind: "devoir" | "quiz";
    id: number;
    title: string;
    max_score: string;
    in_grades: boolean;
    coefficient: string;
    is_visible: boolean;
  }[];
  rows: {
    student: number;
    name: string;
    cells: { score: string | null; status: string }[];
    average: string | null;
    progress: number;
  }[];
};

export default async function GradebookPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const missing = (e: unknown) => {
    if (e instanceof ApiError && (e.status === 404 || e.status === 403)) notFound();
    throw e;
  };
  const [course, book] = await Promise.all([
    apiGet<Course>(`courses/${id}/`).catch(missing),
    apiGet<Gradebook>(`courses/${id}/gradebook/`).catch(missing),
  ]);

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <div className="course-header">
        <div>
          <h1>Carnet de notes</h1>
          <p className="muted">
            {course.title} · {course.class_name}. La moyenne sur 20 reprend les devoirs corrigés et la meilleure
            tentative de chaque quiz, avec le coefficient du bulletin pour ceux qui y comptent (1 pour les autres). La
            progression est la part des activités visibles faites : ressources cochées, devoirs rendus, quiz terminés.
          </p>
        </div>
        <div className="course-actions">
          <a className="button secondary" href={`/api/courses/${course.id}/gradebook`} download>
            <Download size={16} aria-hidden="true" /> Exporter en CSV
          </a>
        </div>
      </div>
      {book.columns.length === 0 ? (
        <p className="empty">Ce cours n'a encore ni devoir ni quiz.</p>
      ) : (
        <div className="table-wrap">
          <table className="gradebook">
            <thead>
              <tr>
                <th scope="col">Élève</th>
                {book.columns.map((c) => (
                  <th scope="col" key={c.key}>
                    <Link href={`/cours/${course.id}/${c.kind}/${c.id}`}>{c.title}</Link>
                    <span className="muted gradebook-sub">
                      {c.kind === "devoir" ? "Devoir" : "Quiz"} · /{fmtScore(c.max_score)}
                      {c.in_grades && ` · bulletin, coef. ${fmtScore(c.coefficient)}`}
                      {!c.is_visible && " · masqué"}
                    </span>
                  </th>
                ))}
                <th scope="col">Moyenne /20</th>
                <th scope="col">Progression</th>
              </tr>
            </thead>
            <tbody>
              {book.rows.map((r) => (
                <tr key={r.student}>
                  <th scope="row">{r.name}</th>
                  {r.cells.map((cell, i) => (
                    <td key={book.columns[i].key}>
                      {cell.score !== null ? (
                        fmtScore(cell.score)
                      ) : (
                        <span className={`muted${cell.status === "à corriger" ? " to-grade" : ""}`}>{cell.status}</span>
                      )}
                    </td>
                  ))}
                  <td className="gradebook-avg">{r.average !== null ? fmtScore(r.average) : "—"}</td>
                  <td>{r.progress} %</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
