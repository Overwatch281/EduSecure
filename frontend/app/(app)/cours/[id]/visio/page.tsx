import { CalendarClock, ExternalLink, Video } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet, getMe, type Page } from "@/lib/api";
import { fmtDateTime, type Course, type SessionAttendance, type VirtualSession } from "@/lib/courses";

import { createSession, deleteSession, updateSession } from "../../visio-actions";

function timeRange(s: VirtualSession) {
  const end = new Date(s.ends_at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" });
  return `${fmtDateTime(s.starts_at)} – ${end} (${s.duration_minutes} min)`;
}

export default async function VisioPage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ visio?: string }>;
}) {
  const { id } = await params;
  const { visio } = await searchParams;
  if (!/^\d+$/.test(id)) notFound();
  const [me, course] = await Promise.all([
    getMe(),
    apiGet<Course>(`courses/${id}/`).catch((e) => {
      if (e instanceof ApiError && e.status === 404) notFound();
      throw e;
    }),
  ]);
  const sessions = (await apiGet<Page<VirtualSession>>(`virtual-sessions/?course=${id}&page_size=200`)).results;
  const team = me.role === "ADMIN" || me.role === "DIRECTION" || me.role === "TEACHER";
  const edit = course.can_edit;
  const upcoming = sessions.filter((s) => s.status !== "terminée");
  const past = sessions.filter((s) => s.status === "terminée").reverse();
  const attendance = team
    ? new Map(
        await Promise.all(
          sessions
            .filter((s) => s.status !== "à venir")
            .map(async (s) => [s.id, await apiGet<SessionAttendance>(`virtual-sessions/${s.id}/attendance/`)] as const),
        ),
      )
    : new Map<number, SessionAttendance>();

  const card = (s: VirtualSession) => {
    const att = attendance.get(s.id);
    return (
      <li key={s.id} className={`card visio-card${s.is_visible ? "" : " is-hidden"}`}>
        <div className="visio-head">
          <span className="resource-icon kind-visio" aria-hidden="true">
            <Video size={18} />
          </span>
          <div className="resource-body">
            <h3>{s.title}</h3>
            <span className="muted resource-info">
              <CalendarClock size={14} className="inline-icon" aria-hidden="true" /> {timeRange(s)}
            </span>
          </div>
          <span
            className={`pill status-${s.status === "en cours" ? "live" : s.status === "à venir" ? "soon" : "past"}`}
          >
            {s.status === "en cours" ? "Ouverte" : s.status === "à venir" ? "À venir" : "Terminée"}
          </span>
        </div>
        {s.description && <p className="visio-desc">{s.description}</p>}
        {!s.is_visible && <p className="muted">Masquée aux élèves.</p>}
        <div className="visio-actions">
          {s.status !== "terminée" &&
            me.role !== "PARENT" &&
            (s.joinable ? (
              <form action={`/api/visio/${s.id}/join`} method="post" target="_blank">
                <button type="submit">
                  <Video size={16} aria-hidden="true" /> Rejoindre
                  <span className="sr-only"> (nouvel onglet)</span>
                </button>
              </form>
            ) : (
              <p className="muted">Le bouton « Rejoindre » apparaît 15 minutes avant le début.</p>
            ))}
          {s.recording_url && (
            <a className="button secondary" href={s.recording_url} target="_blank" rel="noopener noreferrer">
              <ExternalLink size={16} aria-hidden="true" /> Voir l'enregistrement
              <span className="sr-only"> (nouvel onglet)</span>
            </a>
          )}
        </div>
        {team && s.url && (
          <p className="muted visio-link">
            Lien : <code>{s.url}</code>
          </p>
        )}
        {att && (
          <details>
            <summary>
              Présences : {att.students.filter((r) => r.joined).length} / {att.students.length} élève(s) connecté(s)
            </summary>
            <ul className="attendance-list">
              {att.students.map((r) => (
                <li key={r.student} className={r.joined ? "joined" : "absent"}>
                  {r.name} :{" "}
                  {r.joined && r.first_joined_at ? `connecté le ${fmtDateTime(r.first_joined_at)}` : "pas connecté"}
                </li>
              ))}
            </ul>
          </details>
        )}
        {edit && (
          <details className="editor">
            <summary>Modifier</summary>
            <ActionForm action={updateSession} submitLabel="Enregistrer" resetOnSuccess={false}>
              <input type="hidden" name="id" value={s.id} />
              <label>
                Titre
                <input name="title" required maxLength={150} defaultValue={s.title} />
              </label>
              <label>
                Début
                <input name="starts_at" type="datetime-local" required defaultValue={s.starts_at_input} />
              </label>
              <label>
                Durée (minutes)
                <input
                  name="duration_minutes"
                  type="number"
                  min={5}
                  max={480}
                  step={5}
                  required
                  defaultValue={s.duration_minutes}
                />
              </label>
              {s.url && (
                <label className="wide">
                  Lien de la visioconférence
                  <input name="url" type="url" required pattern="https://.*" defaultValue={s.url} />
                </label>
              )}
              <label>
                Description
                <textarea name="description" rows={3} maxLength={2000} defaultValue={s.description} />
              </label>
              <label className="wide">
                Lien de l'enregistrement (facultatif)
                <input name="recording_url" type="url" defaultValue={s.recording_url} placeholder="https://…" />
              </label>
            </ActionForm>
            <div className="row-actions">
              <ActionForm
                action={updateSession}
                submitLabel={s.is_visible ? "Masquer aux élèves" : "Montrer aux élèves"}
                className="inline-form"
              >
                <input type="hidden" name="id" value={s.id} />
                <input type="hidden" name="is_visible" value={s.is_visible ? "false" : "true"} />
              </ActionForm>
              <ActionForm
                action={deleteSession}
                submitLabel="Supprimer"
                confirmLabel="Confirmer la suppression"
                className="inline-form"
              >
                <input type="hidden" name="id" value={s.id} />
              </ActionForm>
            </div>
          </details>
        )}
      </li>
    );
  };

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <h1>Classes virtuelles</h1>
      <p className="muted">
        {course.title} · {course.class_name}. Les séances en visioconférence s'ouvrent dans un nouvel onglet ; la
        connexion de chaque élève est notée pour le suivi des présences.
      </p>
      {visio === "fermee" && (
        <p className="error" role="alert">
          Cette classe virtuelle n'est pas ouverte pour l'instant : on peut la rejoindre 15 minutes avant le début et
          jusqu'à la fin prévue.
        </p>
      )}

      {edit && (
        <details className="editor" open={sessions.length === 0}>
          <summary>Planifier une classe virtuelle</summary>
          <ActionForm action={createSession} submitLabel="Planifier">
            <input type="hidden" name="course" value={course.id} />
            <label>
              Titre
              <input name="title" required maxLength={150} placeholder="Correction du contrôle" />
            </label>
            <label>
              Début
              <input name="starts_at" type="datetime-local" required />
            </label>
            <label>
              Durée (minutes)
              <input name="duration_minutes" type="number" min={5} max={480} step={5} defaultValue={60} required />
            </label>
            <fieldset className="choices visio-link-choice">
              <legend>Lien de la visioconférence</legend>
              <label className="check">
                <input type="radio" name="link_kind" value="jitsi" defaultChecked /> Créer automatiquement une salle
                Jitsi Meet (gratuit, sans compte)
              </label>
              <label className="check">
                <input type="radio" name="link_kind" value="own" /> Utiliser mon propre lien (BigBlueButton, Teams,
                Zoom, Google Meet…)
              </label>
              <label>
                Mon lien (si choisi ci-dessus)
                <input name="url" type="url" placeholder="https://…" pattern="https://.*" />
              </label>
            </fieldset>
            <label>
              Description (facultatif)
              <textarea
                name="description"
                rows={3}
                maxLength={2000}
                placeholder="Préparez vos questions sur le chapitre 2."
              />
            </label>
            <label className="check full">
              <input type="checkbox" name="is_visible" defaultChecked /> Visible par les élèves (ils sont prévenus,
              ainsi que leurs parents)
            </label>
          </ActionForm>
        </details>
      )}

      <h2>À venir</h2>
      {upcoming.length === 0 ? (
        <p className="empty">Aucune classe virtuelle prévue.</p>
      ) : (
        <ul className="visio-list">{upcoming.map(card)}</ul>
      )}
      {past.length > 0 && (
        <>
          <h2>Séances passées</h2>
          <ul className="visio-list">{past.map(card)}</ul>
        </>
      )}
    </>
  );
}
