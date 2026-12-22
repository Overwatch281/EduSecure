import Link from "next/link";
import { notFound } from "next/navigation";

import { ProgressBar } from "@/components/ProgressBar";
import { ApiError, apiGet } from "@/lib/api";
import type { Course, Progress } from "@/lib/courses";

type Row = Progress & { student: number; name: string };

export default async function CourseProgressPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const [course, data] = await Promise.all([
    apiGet<Course>(`courses/${id}/`),
    apiGet<{ students: Row[] }>(`courses/${id}/progress/`),
  ]).catch((e) => {
    if (e instanceof ApiError && (e.status === 404 || e.status === 403)) notFound();
    throw e;
  });
  const average = data.students.length
    ? Math.round(data.students.reduce((sum, r) => sum + r.percent, 0) / data.students.length)
    : 0;

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <h1>Suivi des élèves</h1>
      <p className="muted">
        Ressources visibles marquées comme terminées par chaque élève de {course.class_name}. Moyenne de la classe :{" "}
        {average} %.
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Élève</th>
              <th>Progression</th>
            </tr>
          </thead>
          <tbody>
            {data.students.map((r) => (
              <tr key={r.student}>
                <td>{r.name}</td>
                <td className="progress-cell">
                  <ProgressBar progress={r} label={`Progression de ${r.name}`} />
                </td>
              </tr>
            ))}
            {data.students.length === 0 && (
              <tr>
                <td colSpan={2} className="muted">
                  Aucun élève dans cette classe.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
