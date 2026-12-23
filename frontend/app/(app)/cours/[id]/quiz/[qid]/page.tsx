import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { QuestionForm } from "@/components/QuestionForm";
import { ApiError, apiGet, getMe, type Page } from "@/lib/api";
import {
  fmtDateTime,
  fmtScore,
  gradesLabel,
  plural,
  quizStatus,
  type Attempt,
  type Course,
  type Quiz,
} from "@/lib/courses";

import { createQuestion, deleteQuestion, deleteQuiz, setQuizVisible, startQuiz } from "../../../actions";

type EditorQuestion = {
  id: number;
  kind: string;
  kind_label: string;
  text: string;
  points: string;
  explanation: string;
  choices: { id: number; text: string; is_correct: boolean }[];
};
type Results = {
  students: {
    student: number;
    name: string;
    attempts: number;
    best_score: string | null;
    best_attempt: number | null;
  }[];
};

export default async function QuizPage({ params }: { params: Promise<{ id: string; qid: string }> }) {
  const { id, qid } = await params;
  if (!/^\d+$/.test(id) || !/^\d+$/.test(qid)) notFound();
  const me = await getMe();
  const [course, quiz] = await Promise.all([apiGet<Course>(`courses/${id}/`), apiGet<Quiz>(`quizzes/${qid}/`)]).catch(
    (e) => {
      if (e instanceof ApiError && (e.status === 404 || e.status === 403)) notFound();
      throw e;
    },
  );
  if (quiz.course !== course.id) notFound();
  const team = me.role !== "STUDENT" && me.role !== "PARENT";
  const [editor, results, attempts] = await Promise.all([
    team ? apiGet<{ locked: boolean; questions: EditorQuestion[] }>(`quizzes/${qid}/questions/`) : null,
    team ? apiGet<Results>(`quizzes/${qid}/results/`) : null,
    team ? null : apiGet<Page<Attempt>>(`quiz-attempts/?quiz=${qid}`),
  ]);
  const state = quiz.my_state;
  const status = me.role === "STUDENT" ? quizStatus(quiz) : null;
  const canStart =
    me.role === "STUDENT" &&
    (state?.in_progress || (quiz.is_open && quiz.question_count > 0 && state?.attempts_left !== 0));
  const editable = course.can_edit;
  const totalPoints = editor?.questions.reduce((sum, q) => sum + Number(q.points), 0) ?? 0;

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <div className="course-header">
        <div>
          <h1>{quiz.title}</h1>
          <p className="muted">
            {quiz.question_count} question{quiz.question_count > 1 ? "s" : ""} · noté sur {fmtScore(quiz.max_score)}
            {quiz.time_limit_minutes ? ` · ${quiz.time_limit_minutes} min` : " · sans limite de temps"}
            {" · "}
            {quiz.max_attempts === 0
              ? "tentatives illimitées"
              : `${quiz.max_attempts} tentative${quiz.max_attempts > 1 ? "s" : ""}`}
            {gradesLabel(quiz.in_grades)}
          </p>
          {(quiz.opens_at || quiz.closes_at) && (
            <p className="muted">
              {quiz.opens_at && `Ouvert à partir du ${fmtDateTime(quiz.opens_at)}. `}
              {quiz.closes_at && `Fermé après le ${fmtDateTime(quiz.closes_at)}.`}
            </p>
          )}
        </div>
        {status && <span className={`status status-${status.tone}`}>{status.label}</span>}
        {editable && (
          <div className="course-actions">
            <ActionForm
              action={setQuizVisible}
              submitLabel={quiz.is_visible ? "Masquer aux élèves" : "Ouvrir aux élèves"}
              className="inline-form"
            >
              <input type="hidden" name="id" value={quiz.id} />
              <input type="hidden" name="visible" value={quiz.is_visible ? "false" : "true"} />
            </ActionForm>
            <ActionForm
              action={deleteQuiz}
              submitLabel="Supprimer"
              confirmLabel="Supprimer le quiz et les résultats"
              className="inline-form discreet"
            >
              <input type="hidden" name="id" value={quiz.id} />
              <input type="hidden" name="course" value={course.id} />
            </ActionForm>
          </div>
        )}
      </div>
      {team && !quiz.is_visible && (
        <p className="notice">
          {quiz.question_count > 0
            ? "Ce quiz est masqué. Vérifiez les questions et les dates, puis cliquez sur « Ouvrir aux élèves » : ils seront prévenus."
            : "Ce quiz est masqué. Ajoutez les questions, puis cliquez sur « Ouvrir aux élèves » : ils seront prévenus."}
        </p>
      )}
      {quiz.description && <article className="card page-content">{quiz.description}</article>}

      {me.role === "STUDENT" && (
        <section className="admin-section">
          {canStart ? (
            <ActionForm
              action={startQuiz}
              submitLabel={
                state?.in_progress
                  ? "Reprendre le quiz"
                  : state?.attempts_used
                    ? "Nouvelle tentative"
                    : "Commencer le quiz"
              }
              className="inline-form start-quiz"
            >
              <input type="hidden" name="quiz" value={quiz.id} />
              <input type="hidden" name="course" value={course.id} />
              {quiz.time_limit_minutes && !state?.in_progress && (
                <span className="muted">Le minuteur démarre dès que vous commencez.</span>
              )}
            </ActionForm>
          ) : (
            <p className="muted">
              {!quiz.is_open
                ? "Ce quiz n'est pas ouvert en ce moment."
                : state?.attempts_left === 0
                  ? "Vous avez utilisé toutes vos tentatives."
                  : "Ce quiz ne contient encore aucune question."}
            </p>
          )}
          {state?.attempts_left != null && state.attempts_left > 0 && (
            <p className="muted">
              Tentative{state.attempts_left > 1 ? "s" : ""} restante{state.attempts_left > 1 ? "s" : ""} :{" "}
              {state.attempts_left}
            </p>
          )}
        </section>
      )}

      {attempts && attempts.results.length > 0 && (
        <section className="admin-section">
          <h2>{me.role === "PARENT" ? "Résultats" : "Mes tentatives"}</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  {me.role === "PARENT" && <th>Élève</th>}
                  <th>Commencée</th>
                  <th>Terminée</th>
                  <th>Note</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {attempts.results.map((a) => (
                  <tr key={a.id}>
                    {me.role === "PARENT" && <td>{a.student_name}</td>}
                    <td>{fmtDateTime(a.started_at)}</td>
                    <td>{a.submitted_at ? fmtDateTime(a.submitted_at) : "—"}</td>
                    <td>
                      {a.submitted_at ? `${fmtScore(a.score)}/${fmtScore(a.max_score)}` : "En cours"}
                      {a.expired && <span className="status status-danger">temps écoulé</span>}
                    </td>
                    <td>
                      {a.submitted_at && me.role === "STUDENT" && (
                        <Link href={`/cours/${course.id}/quiz/${quiz.id}/tentative/${a.id}`}>Voir la correction</Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {results && (
        <section className="admin-section">
          <h2>Résultats des élèves</h2>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Élève</th>
                  <th>Tentatives</th>
                  <th>Meilleure note</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {results.students.map((r) => (
                  <tr key={r.student}>
                    <td>{r.name}</td>
                    <td>{r.attempts}</td>
                    <td>
                      {r.best_attempt ? (
                        `${fmtScore(r.best_score)}/${fmtScore(quiz.max_score)}`
                      ) : (
                        <span className="muted">—</span>
                      )}
                    </td>
                    <td>
                      {r.best_attempt && (
                        <Link href={`/cours/${course.id}/quiz/${quiz.id}/tentative/${r.best_attempt}`}>
                          Voir la copie de {r.name}
                        </Link>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}

      {editor && (
        <section className="admin-section">
          <h2>
            Questions ({editor.questions.length} · {plural(totalPoints, "point")})
          </h2>
          {editor.locked && (
            <p className="notice">Des élèves ont commencé ce quiz : les questions ne peuvent plus être modifiées.</p>
          )}
          <ol className="question-list">
            {editor.questions.map((q) => (
              <li key={q.id} className="card">
                <div className="question-head">
                  <span className="muted">
                    {q.kind_label} · {plural(Number(q.points), "pt")}
                  </span>
                  {editable && !editor.locked && (
                    <ActionForm
                      action={deleteQuestion}
                      submitLabel="Supprimer"
                      confirmLabel="Confirmer"
                      className="inline-form discreet row-actions"
                    >
                      <input type="hidden" name="id" value={q.id} />
                    </ActionForm>
                  )}
                </div>
                <p className="pre question-text">{q.text}</p>
                <ul className="answer-key">
                  {q.choices.map((c) => (
                    <li key={c.id} className={c.is_correct ? "is-correct" : undefined}>
                      {c.is_correct ? "✓ " : "✗ "}
                      {c.text}
                    </li>
                  ))}
                </ul>
                {q.explanation && <p className="muted">Explication : {q.explanation}</p>}
              </li>
            ))}
          </ol>
          {editable && !editor.locked && (
            <details className="editor" open>
              <summary>Ajouter une question</summary>
              <QuestionForm quiz={quiz.id} action={createQuestion} />
            </details>
          )}
        </section>
      )}
    </>
  );
}
