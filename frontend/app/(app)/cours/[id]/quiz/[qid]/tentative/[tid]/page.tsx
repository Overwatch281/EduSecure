import Link from "next/link";
import { notFound } from "next/navigation";

import { AttemptRunner } from "@/components/AttemptRunner";
import { ApiError, apiGet, getMe } from "@/lib/api";
import { fmtDateTime, fmtScore, plural, type Attempt, type AttemptQuestion } from "@/lib/courses";

import { autosaveAttempt, submitAttempt } from "../../../../../actions";

function Review({ q, answer }: { q: AttemptQuestion; answer: number[] | string | undefined }) {
  const earned = q.earned !== undefined ? Number(q.earned) : null;
  const full = earned !== null && earned >= Number(q.points);
  const chosen = Array.isArray(answer) ? answer : [];
  return (
    <div
      className={`card question review${earned === null ? "" : full ? " is-right" : earned > 0 ? " is-partial" : " is-wrong"}`}
    >
      <p className="question-head">
        <strong>Question {q.number}</strong>
        {earned !== null && (
          <span className={`status status-${full ? "success" : earned > 0 ? "warning" : "danger"}`}>
            {earned.toLocaleString("fr-FR")}/{plural(Number(q.points), "pt")}
          </span>
        )}
      </p>
      <p className="pre question-text">{q.text}</p>
      {q.kind === "SHORT" ? (
        <>
          <p>
            Votre réponse : <strong>{typeof answer === "string" && answer ? answer : "—"}</strong>
          </p>
          {q.correct && <p className="muted">Réponse attendue : {q.correct.join(" ou ")}</p>}
        </>
      ) : (
        <ul className="answer-key">
          {q.choices.map((c) => {
            const picked = chosen.includes(c.id);
            const correct = q.correct?.includes(c.id);
            return (
              <li key={c.id} className={correct ? "is-correct" : picked ? "is-wrong" : undefined}>
                {picked ? "● " : "○ "}
                {c.text}
                {correct && <span className="sr-only"> (bonne réponse)</span>}
                {picked && <span className="muted"> · votre choix</span>}
              </li>
            );
          })}
        </ul>
      )}
      {q.explanation && <p className="muted">{q.explanation}</p>}
    </div>
  );
}

export default async function AttemptPage({ params }: { params: Promise<{ id: string; qid: string; tid: string }> }) {
  const { id, qid, tid } = await params;
  if (![id, qid, tid].every((v) => /^\d+$/.test(v))) notFound();
  const me = await getMe();
  const attempt = await apiGet<Attempt>(`quiz-attempts/${tid}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  if (attempt.quiz !== Number(qid) || attempt.course !== Number(id)) notFound();
  const running = !attempt.submitted_at && me.role === "STUDENT";

  return (
    <>
      <p className="breadcrumb">
        <Link href={`/cours/${id}`}>Cours</Link> / <Link href={`/cours/${id}/quiz/${qid}`}>{attempt.quiz_title}</Link>
      </p>
      <h1>{attempt.quiz_title}</h1>
      {running ? (
        <AttemptRunner attempt={attempt} autosave={autosaveAttempt} submit={submitAttempt} />
      ) : (
        <>
          <div className="card result">
            <p className="muted">
              {me.role !== "STUDENT" && `${attempt.student_name} · `}
              Terminé le {attempt.submitted_at ? fmtDateTime(attempt.submitted_at) : "—"}
              {attempt.expired && " (temps écoulé : réponses enregistrées corrigées)"}
            </p>
            <p className="result-score">
              {fmtScore(attempt.score)}
              <span>/{fmtScore(attempt.max_score)}</span>
            </p>
            <p className="muted">
              {fmtScore(attempt.points)} sur {plural(Number(attempt.max_points), "point")}
            </p>
          </div>
          {attempt.questions.some((q) => q.correct) ? (
            attempt.questions.map((q) => <Review key={q.id} q={q} answer={attempt.answers[String(q.id)]} />)
          ) : (
            <p className="muted">L&apos;enseignant a choisi de ne pas montrer la correction détaillée.</p>
          )}
          <p>
            <Link href={`/cours/${id}/quiz/${qid}`}>← Retour au quiz</Link>
          </p>
        </>
      )}
    </>
  );
}
