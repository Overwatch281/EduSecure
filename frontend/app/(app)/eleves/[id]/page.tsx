import Link from "next/link";
import { notFound } from "next/navigation";

import { apiGet, ApiError } from "@/lib/api";

type ReportCard = {
  student_name: string;
  term: number;
  subjects: { subject: string; average: string }[];
  overall_average: string | null;
  absences: number;
  unjustified_absences: number;
  lates: number;
};

export default async function ReportCardPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ term?: string }>;
}) {
  const { id } = await params;
  const { term = "1" } = await searchParams;
  if (!/^\d+$/.test(id)) notFound();
  const safeTerm = ["1", "2", "3"].includes(term) ? term : "1";

  let card: ReportCard;
  try {
    card = await apiGet<ReportCard>(`students/${id}/report-card/?term=${safeTerm}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }

  return (
    <>
      <p>
        <Link href="/eleves">← Élèves</Link>
      </p>
      <div className="section-head">
        <h1>Bulletin de {card.student_name}</h1>
        <Link className="button secondary" href={`/scolarite/${id}`}>
          Certificat de scolarité
        </Link>
      </div>
      <nav className="search" aria-label="Trimestre">
        {["1", "2", "3"].map((t) => (
          <Link
            key={t}
            href={`?term=${t}`}
            className={t === safeTerm ? "button" : undefined}
            aria-current={t === safeTerm ? "page" : undefined}
          >
            Trimestre {t}
          </Link>
        ))}
      </nav>
      <div className="cards" style={{ marginBottom: "1rem" }}>
        <div className="card">
          <div className="stat">{card.overall_average?.replace(".", ",") ?? "—"}</div>
          <div className="muted">moyenne générale / 20</div>
        </div>
        <div className="card">
          <div className="stat">{card.unjustified_absences}</div>
          <div className="muted">
            {card.absences === 0 ? "aucune absence" : `absence(s) non justifiée(s) sur ${card.absences}`}
          </div>
        </div>
        <div className="card">
          <div className="stat">{card.lates}</div>
          <div className="muted">retards</div>
        </div>
      </div>
      {card.subjects.length === 0 ? (
        <p className="muted">Aucune note pour ce trimestre.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Matière</th>
                <th>Moyenne / 20</th>
              </tr>
            </thead>
            <tbody>
              {card.subjects.map((s) => (
                <tr key={s.subject}>
                  <td>{s.subject}</td>
                  <td>{s.average.replace(".", ",")}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="muted">Les absences et retards sont comptés sur toute l&apos;année.</p>
    </>
  );
}
