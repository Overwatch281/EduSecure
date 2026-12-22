"use client";

import { useRouter } from "next/navigation";
import { useCallback, useEffect, useRef, useState, useTransition } from "react";

import type { ActionState } from "@/lib/api";
import type { Attempt } from "@/lib/courses";

type Answers = Record<string, number[] | string>;
type Action = (state: ActionState, form: FormData) => Promise<ActionState>;

function payload(attempt: number, answers: Answers) {
  const form = new FormData();
  form.set("attempt", String(attempt));
  form.set("answers", JSON.stringify(answers));
  return form;
}

function remaining(deadline: string | null) {
  return deadline ? Math.max(0, Math.floor((new Date(deadline).getTime() - Date.now()) / 1000)) : null;
}

/** Passage d'un quiz : réponses enregistrées automatiquement, minuteur, envoi automatique à la fin du temps. */
export function AttemptRunner({ attempt, autosave, submit }: { attempt: Attempt; autosave: Action; submit: Action }) {
  const router = useRouter();
  const [answers, setAnswers] = useState<Answers>(attempt.answers ?? {});
  const [left, setLeft] = useState<number | null>(() => remaining(attempt.deadline));
  const [saved, setSaved] = useState<"saved" | "saving" | "error" | null>(null);
  const [armed, setArmed] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, startTransition] = useTransition();
  const dirty = useRef(false);
  const sent = useRef(false);

  const send = useCallback(() => {
    if (sent.current) return;
    sent.current = true;
    startTransition(async () => {
      const result = await submit({}, payload(attempt.id, answers));
      if (result.error) {
        setError(result.error);
        sent.current = false;
      }
      router.refresh();
    });
  }, [answers, attempt.id, router, submit]);

  // Sauvegarde automatique, une seconde et demie après la dernière réponse.
  useEffect(() => {
    if (!dirty.current) return;
    setSaved("saving");
    const timer = setTimeout(async () => {
      const result = await autosave({}, payload(attempt.id, answers));
      setSaved(result.error ? "error" : "saved");
    }, 1500);
    return () => clearTimeout(timer);
  }, [answers, attempt.id, autosave]);

  // Minuteur : envoi automatique quand le temps est écoulé.
  useEffect(() => {
    if (left === null) return;
    if (left <= 0) {
      send();
      return;
    }
    const timer = setTimeout(() => setLeft(remaining(attempt.deadline)), 1000);
    return () => clearTimeout(timer);
  }, [left, attempt.deadline, send]);

  function update(questionId: number, value: number[] | string) {
    dirty.current = true;
    setArmed(false);
    setAnswers((current) => ({ ...current, [String(questionId)]: value }));
  }

  const answered = attempt.questions.filter((q) => {
    const a = answers[String(q.id)];
    return Array.isArray(a) ? a.length > 0 : typeof a === "string" && a.trim() !== "";
  }).length;

  return (
    <form
      className="attempt"
      onSubmit={(e) => {
        e.preventDefault();
        if (!armed) setArmed(true);
        else send();
      }}
    >
      <div className="attempt-bar" role="status" aria-live="polite">
        <span>
          {answered}/{attempt.questions.length} questions répondues
        </span>
        {saved === "saving" && <span className="muted">Enregistrement…</span>}
        {saved === "saved" && <span className="muted">Réponses enregistrées</span>}
        {saved === "error" && <span className="error">Réponses non enregistrées</span>}
        {left !== null && (
          <span className={`timer${left < 60 ? " timer-low" : ""}`}>
            Temps restant : {Math.floor(left / 60)}:{String(left % 60).padStart(2, "0")}
          </span>
        )}
      </div>

      {attempt.questions.map((q) => {
        const value = answers[String(q.id)];
        const selected = Array.isArray(value) ? value : [];
        return (
          <fieldset key={q.id} className="card question">
            <legend>
              <span className="question-number">Question {q.number}</span>
              <span className="muted">
                {" "}
                · {Number(q.points).toLocaleString("fr-FR")} pt{Number(q.points) > 1 ? "s" : ""}
                {q.kind === "MULTIPLE" && " · plusieurs réponses possibles"}
              </span>
            </legend>
            <p className="pre question-text">{q.text}</p>
            {q.kind === "SHORT" ? (
              <label>
                Votre réponse
                <input
                  value={typeof value === "string" ? value : ""}
                  maxLength={500}
                  onChange={(e) => update(q.id, e.target.value)}
                />
              </label>
            ) : (
              <div className="options">
                {q.choices.map((c) => (
                  <label key={c.id} className="option">
                    <input
                      type={q.kind === "MULTIPLE" ? "checkbox" : "radio"}
                      name={`q${q.id}`}
                      checked={selected.includes(c.id)}
                      onChange={(e) =>
                        update(
                          q.id,
                          q.kind === "MULTIPLE"
                            ? e.target.checked
                              ? [...selected, c.id]
                              : selected.filter((id) => id !== c.id)
                            : [c.id],
                        )
                      }
                    />
                    <span>{c.text}</span>
                  </label>
                ))}
              </div>
            )}
          </fieldset>
        );
      })}

      <div className="form-actions">
        <button type="submit" disabled={pending} className={armed ? "danger" : undefined}>
          {pending ? "Envoi…" : armed ? "Confirmer : terminer le quiz" : "Terminer et envoyer"}
        </button>
        {armed && (
          <button type="button" className="link" onClick={() => setArmed(false)}>
            Continuer à répondre
          </button>
        )}
        {armed && answered < attempt.questions.length && (
          <span className="error">Attention : {attempt.questions.length - answered} question(s) sans réponse.</span>
        )}
        {error && (
          <span className="error" role="alert">
            {error}
          </span>
        )}
      </div>
    </form>
  );
}
