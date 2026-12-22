"use client";

import { useState } from "react";

import { ActionForm } from "@/components/ActionForm";
import type { ActionState } from "@/lib/api";

const SLOTS = [0, 1, 2, 3, 4, 5];

/** Ajout d'une question : les champs changent selon le type (choix unique ou multiple, vrai/faux, réponse courte). */
export function QuestionForm({
  quiz,
  action,
}: {
  quiz: number;
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
}) {
  const [kind, setKind] = useState("SINGLE");
  const multiple = kind === "MULTIPLE";
  return (
    <ActionForm action={action} submitLabel="Ajouter la question" className="form question-form">
      <input type="hidden" name="quiz" value={quiz} />
      <label>
        Type de question
        <select name="kind" aria-label="Type de question" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="SINGLE">Choix unique (QCM)</option>
          <option value="MULTIPLE">Choix multiples</option>
          <option value="TRUE_FALSE">Vrai ou faux</option>
          <option value="SHORT">Réponse courte</option>
        </select>
      </label>
      <label>
        Points
        <input name="points" type="number" min={0.5} max={100} step="0.5" defaultValue={1} required />
      </label>
      <label className="wide">
        Énoncé
        <textarea name="text" required rows={3} maxLength={5000} />
      </label>

      {(kind === "SINGLE" || multiple) && (
        <fieldset className="choices wide">
          <legend>
            Propositions ({multiple ? "cochez toutes les bonnes réponses" : "cochez la bonne réponse"}). Laissez vides
            celles qui ne servent pas.
          </legend>
          {SLOTS.map((i) => (
            <div key={`${kind}-${i}`} className="choice-row">
              <input
                type={multiple ? "checkbox" : "radio"}
                name="correct"
                value={i}
                aria-label={`Proposition ${i + 1} correcte`}
                required={!multiple && i === 0}
              />
              <input name={`choice_${i}`} aria-label={`Proposition ${i + 1}`} maxLength={500} required={i < 2} />
            </div>
          ))}
        </fieldset>
      )}

      {kind === "TRUE_FALSE" && (
        <fieldset className="choices wide">
          <legend>L&apos;affirmation est :</legend>
          <label className="check">
            <input type="radio" name="answer" value="true" defaultChecked /> Vraie
          </label>
          <label className="check">
            <input type="radio" name="answer" value="false" /> Fausse
          </label>
        </fieldset>
      )}

      {kind === "SHORT" && (
        <label className="wide">
          Réponses acceptées, une par ligne (majuscules, accents et espaces ne comptent pas)
          <textarea name="accepted" required rows={3} placeholder={"Paris\nla ville de Paris"} />
        </label>
      )}

      <label className="wide">
        Explication montrée après la correction (facultatif)
        <input name="explanation" maxLength={5000} />
      </label>
    </ActionForm>
  );
}
