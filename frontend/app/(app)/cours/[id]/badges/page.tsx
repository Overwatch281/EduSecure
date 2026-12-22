import { ScrollText } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { BadgeForm } from "@/components/BadgeForm";
import { ApiError, apiGet, getMe, type Page } from "@/lib/api";
import { badgeIcon, criterionText, type Badge, type BadgeAwardItem } from "@/lib/badges";
import { fmtDateTime, type CourseDetail } from "@/lib/courses";

import { createBadge, deleteBadge, grantBadge, revokeBadge } from "../../actions";

type Progress = { students: { student: number; name: string }[] };

export default async function BadgesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const me = await getMe();
  const course = await apiGet<CourseDetail>(`courses/${id}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const badges = (await apiGet<Page<Badge>>(`badges/?course=${id}&page_size=100`)).results;
  const team = me.role !== "STUDENT" && me.role !== "PARENT";
  const edit = course.can_edit;
  const [roster, awards] = team
    ? await Promise.all([
        apiGet<Progress>(`courses/${id}/progress/`),
        Promise.all(badges.map((b) => apiGet<BadgeAwardItem[]>(`badges/${b.id}/awards/`))),
      ])
    : [null, []];

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <h1>Badges et certificats</h1>
      <p className="muted">
        {team
          ? "Les badges automatiques sont attribués dès qu'un élève remplit la condition ; un badge obtenu n'est jamais retiré automatiquement."
          : "Terminez le cours et obtenez de bons résultats pour débloquer ces badges."}
      </p>

      {badges.length === 0 && <p className="empty">Aucun badge pour ce cours.</p>}
      <ul className="badge-grid">
        {badges.map((b, i) => {
          const Icon = badgeIcon(b.icon);
          const earned = Array.isArray(b.earned) ? b.earned.length > 0 : b.earned === true;
          const list = awards[i] ?? [];
          const holders = new Set(list.map((a) => a.student));
          return (
            <li key={b.id} className={`card badge-card${!team && !earned ? " locked" : ""}`}>
              <span className={`badge-medal icon-${b.icon}`} aria-hidden="true">
                <Icon size={28} />
              </span>
              <div className="badge-text">
                <h2>{b.name}</h2>
                {b.description && <p>{b.description}</p>}
                <p className="muted">
                  {criterionText(b)}
                  {b.is_certificate && " · donne un certificat"}
                </p>
                {!team && (
                  <p className={earned ? "status status-success" : "status"}>
                    {Array.isArray(b.earned)
                      ? earned
                        ? `Obtenu par ${b.earned.join(", ")}`
                        : "Pas encore obtenu"
                      : earned
                        ? "Obtenu"
                        : "Pas encore obtenu"}
                  </p>
                )}
                {team && (
                  <details className="editor">
                    <summary>
                      {b.award_count === 0
                        ? "Aucun élève ne l'a encore obtenu"
                        : b.award_count === 1
                          ? "1 élève l'a obtenu"
                          : `${b.award_count} élèves l'ont obtenu`}
                    </summary>
                    {list.length > 0 && (
                      <ul className="award-list">
                        {list.map((a) => (
                          <li key={a.id}>
                            <span>
                              {a.student_name} · {fmtDateTime(a.awarded_at)}
                              {a.awarded_by_name ? ` · par ${a.awarded_by_name}` : " · automatique"}
                            </span>
                            {b.is_certificate && (
                              <Link href={`/certificat/${a.id}`}>
                                <ScrollText size={14} className="inline-icon" aria-hidden="true" /> Certificat
                              </Link>
                            )}
                            {edit && (
                              <ActionForm
                                action={revokeBadge}
                                submitLabel="Retirer"
                                confirmLabel="Confirmer le retrait"
                                className="inline-form discreet"
                              >
                                <input type="hidden" name="id" value={b.id} />
                                <input type="hidden" name="student" value={a.student} />
                              </ActionForm>
                            )}
                          </li>
                        ))}
                      </ul>
                    )}
                    {edit && roster && (
                      <ActionForm key={list.length} action={grantBadge} submitLabel="Attribuer" className="inline-form">
                        <input type="hidden" name="id" value={b.id} />
                        <label>
                          Attribuer à
                          <select name="student" required defaultValue="">
                            <option value="" disabled>
                              Choisir un élève
                            </option>
                            {roster.students
                              .filter((s) => !holders.has(s.student))
                              .map((s) => (
                                <option key={s.student} value={s.student}>
                                  {s.name}
                                </option>
                              ))}
                          </select>
                        </label>
                      </ActionForm>
                    )}
                    {edit && (
                      <ActionForm
                        action={deleteBadge}
                        submitLabel="Supprimer le badge"
                        confirmLabel="Confirmer : supprimer le badge et ses attributions"
                        className="inline-form discreet"
                      >
                        <input type="hidden" name="id" value={b.id} />
                      </ActionForm>
                    )}
                  </details>
                )}
              </div>
            </li>
          );
        })}
      </ul>

      {edit && (
        <details className="editor" open={badges.length === 0}>
          <summary>Créer un badge</summary>
          <BadgeForm course={course.id} action={createBadge} />
        </details>
      )}
    </>
  );
}
