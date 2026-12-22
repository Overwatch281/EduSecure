import { ScrollText } from "lucide-react";
import Link from "next/link";

import { apiGet, getMe, type Page } from "@/lib/api";
import { badgeIcon, criterionText, type BadgeAwardItem } from "@/lib/badges";
import { fmtDateTime } from "@/lib/courses";

export default async function MyBadgesPage() {
  const me = await getMe();
  const awards = (await apiGet<Page<BadgeAwardItem>>("badge-awards/?page_size=200")).results;
  const parent = me.role === "PARENT";

  return (
    <>
      <h1>{parent ? "Badges de mes enfants" : "Mes badges"}</h1>
      <p className="muted">Badges et certificats obtenus dans les cours en ligne.</p>
      {awards.length === 0 ? (
        <p className="empty">
          Aucun badge pour l'instant. Ouvrez un cours et sa page « Badges » pour voir comment les obtenir.
        </p>
      ) : (
        <ul className="badge-grid">
          {awards.map((a) => {
            const Icon = badgeIcon(a.badge.icon);
            return (
              <li key={a.id} className="card badge-card">
                <span className={`badge-medal icon-${a.badge.icon}`} aria-hidden="true">
                  <Icon size={28} />
                </span>
                <div className="badge-text">
                  <h2>{a.badge.name}</h2>
                  <p>
                    <Link href={`/cours/${a.badge.course}`}>{a.course_title}</Link> · {a.class_name}
                  </p>
                  <p className="muted">
                    {parent && `${a.student_name} · `}Obtenu le {fmtDateTime(a.awarded_at)} · {criterionText(a.badge)}
                  </p>
                  {a.badge.is_certificate && (
                    <Link className="button secondary" href={`/certificat/${a.id}`}>
                      <ScrollText size={16} aria-hidden="true" /> Voir le certificat
                    </Link>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
