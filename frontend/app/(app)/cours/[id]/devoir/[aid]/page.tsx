import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet, getMe } from "@/lib/api";
import {
  fileSize,
  fmtDateTime,
  fmtScore,
  submissionStatus,
  type Assignment,
  type Course,
  type Submission,
} from "@/lib/courses";

import { gradeSubmission, submitAssignment } from "../../../actions";

type Row = { student: number; name: string; submission: Submission | null };
type Roster = { can_grade: boolean; students: Row[] };

const ACCEPT = ".pdf,.jpg,.jpeg,.png,.docx,.xlsx,.pptx,.odt,.ods,.odp,.mp3,.mp4";

function FileLink({ s }: { s: Submission }) {
  return s.has_file ? (
    <a href={`/api/submissions/${s.id}/download`} target="_blank" rel="noopener">
      {s.original_name}
    </a>
  ) : null;
}

function SubmitForm({ assignment, mine }: { assignment: number; mine: Submission | null }) {
  return (
    <ActionForm
      action={submitAssignment}
      submitLabel={mine ? "Remplacer mon rendu" : "Rendre le devoir"}
      resetOnSuccess={false}
    >
      <input type="hidden" name="assignment" value={assignment} />
      <label>
        Réponse
        <textarea name="text" rows={6} maxLength={20000} defaultValue={mine?.text ?? ""} />
      </label>
      <label>
        {mine?.has_file ? "Remplacer le fichier (facultatif, 50 Mo maximum)" : "Fichier (facultatif, 50 Mo maximum)"}
        <input name="file" type="file" accept={ACCEPT} />
      </label>
      {mine?.has_file && (
        <label className="check">
          <input type="checkbox" name="remove_file" />
          Retirer le fichier joint ({mine.original_name})
        </label>
      )}
    </ActionForm>
  );
}

export default async function AssignmentPage({ params }: { params: Promise<{ id: string; aid: string }> }) {
  const { id, aid } = await params;
  if (!/^\d+$/.test(id) || !/^\d+$/.test(aid)) notFound();
  const me = await getMe();
  const notFoundOn404 = (e: unknown) => {
    if (e instanceof ApiError && (e.status === 404 || e.status === 403)) notFound();
    throw e;
  };
  const [course, a] = await Promise.all([
    apiGet<Course>(`courses/${id}/`),
    apiGet<Assignment>(`assignments/${aid}/`),
  ]).catch(notFoundOn404);
  if (a.course !== course.id) notFound();
  const team = me.role !== "STUDENT" && me.role !== "PARENT";
  const roster = team ? await apiGet<Roster>(`assignments/${aid}/submissions/`).catch(() => null) : null;
  const family =
    me.role === "PARENT" ? await apiGet<{ results: Submission[] }>(`submissions/?assignment=${aid}`) : null;
  const mine = a.my_submission;
  const status = me.role === "STUDENT" ? submissionStatus(a) : null;
  const canSubmit = me.role === "STUDENT" && a.is_open && !mine?.graded_at;
  const late = new Date(a.due_at) < new Date();

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <div className="course-header">
        <div>
          <h1>{a.title}</h1>
          <p className="muted">
            À rendre le {fmtDateTime(a.due_at)} · noté sur {fmtScore(a.max_score)}
            {a.in_grades && " · compte dans les notes"}
            {!a.allow_late && " · aucun rendu après la date limite"}
          </p>
        </div>
        {status && <span className={`status status-${status.tone}`}>{status.label}</span>}
      </div>

      <article className="card page-content">{a.instructions}</article>

      {me.role === "STUDENT" && (
        <section className="admin-section">
          <h2>Mon travail</h2>
          {mine && (
            <div className="card submission">
              <p className="muted">
                Rendu le {fmtDateTime(mine.submitted_at)}
                {mine.is_late && " (en retard)"}
              </p>
              {mine.text && <p className="pre">{mine.text}</p>}
              {mine.has_file && (
                <p>
                  Fichier joint : <FileLink s={mine} /> ({fileSize(mine.size)})
                </p>
              )}
              {mine.graded_at && (
                <div className="feedback">
                  <strong>
                    Correction{mine.score !== null && ` : ${fmtScore(mine.score)}/${fmtScore(mine.max_score)}`}
                  </strong>
                  {mine.feedback && <p className="pre">{mine.feedback}</p>}
                </div>
              )}
            </div>
          )}
          {canSubmit ? (
            <>
              {late && <p className="notice">La date limite est passée : votre rendu sera marqué en retard.</p>}
              {mine ? (
                <details className="editor">
                  <summary>Modifier mon rendu</summary>
                  <SubmitForm assignment={a.id} mine={mine} />
                </details>
              ) : (
                <SubmitForm assignment={a.id} mine={null} />
              )}
            </>
          ) : (
            !mine && <p className="notice">La date limite est passée : ce devoir n&apos;accepte plus de rendu.</p>
          )}
        </section>
      )}

      {family && (
        <section className="admin-section">
          <h2>Travail rendu</h2>
          {family.results.length === 0 ? (
            <p className="muted">Pas encore de rendu.</p>
          ) : (
            family.results.map((s) => (
              <div key={s.id} className="card submission">
                <p className="muted">
                  {s.student_name} · rendu le {fmtDateTime(s.submitted_at)}
                  {s.is_late && " (en retard)"}
                </p>
                {s.graded_at && (
                  <p>
                    <strong>Correction{s.score !== null && ` : ${fmtScore(s.score)}/${fmtScore(s.max_score)}`}</strong>
                    {s.feedback && <span className="pre"> {s.feedback}</span>}
                  </p>
                )}
              </div>
            ))
          )}
        </section>
      )}

      {roster && (
        <section className="admin-section">
          <h2>Copies des élèves</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Élève</th>
                  <th>Rendu</th>
                  <th>Travail</th>
                  <th>Correction</th>
                </tr>
              </thead>
              <tbody>
                {roster.students.map(({ student, name, submission: s }) => (
                  <tr key={student}>
                    <td>{name}</td>
                    <td>
                      {s ? (
                        <>
                          {fmtDateTime(s.submitted_at)}
                          {s.is_late && <span className="status status-danger">en retard</span>}
                        </>
                      ) : (
                        <span className="muted">Non rendu</span>
                      )}
                    </td>
                    <td className="work-cell">
                      {s?.text && (
                        <details>
                          <summary>Lire la réponse</summary>
                          <p className="pre">{s.text}</p>
                        </details>
                      )}
                      {s && <FileLink s={s} />}
                    </td>
                    <td>
                      {s && roster.can_grade ? (
                        <ActionForm
                          action={gradeSubmission}
                          submitLabel={s.graded_at ? "Modifier" : "Noter"}
                          className="inline-form grade-form"
                          resetOnSuccess={false}
                        >
                          <input type="hidden" name="id" value={s.id} />
                          <input
                            name="score"
                            inputMode="decimal"
                            aria-label={`Note de ${name} sur ${fmtScore(a.max_score)}`}
                            placeholder={`/${fmtScore(a.max_score)}`}
                            defaultValue={s.score !== null ? fmtScore(s.score) : ""}
                            className="score-input"
                          />
                          <input
                            name="feedback"
                            aria-label={`Commentaire pour ${name}`}
                            placeholder="Commentaire"
                            defaultValue={s.feedback}
                            maxLength={5000}
                          />
                        </ActionForm>
                      ) : s?.graded_at ? (
                        `${fmtScore(s.score)}/${fmtScore(s.max_score)}`
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}
