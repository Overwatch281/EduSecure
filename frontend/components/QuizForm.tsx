"use client";

import { useState } from "react";

import { ActionForm } from "@/components/ActionForm";
import type { ActionState } from "@/lib/api";

/** Création d'un quiz. Il est créé masqué : on ajoute les questions, puis on l'ouvre aux élèves. */
export function QuizForm({
  course,
  section,
  action,
}: {
  course: number;
  section: number;
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
}) {
  const [counts, setCounts] = useState(false);
  return (
    <ActionForm action={action} submitLabel="Créer le quiz et ajouter les questions">
      <input type="hidden" name="course" value={course} />
      <input type="hidden" name="section" value={section} />
      <label>
        Titre
        <input name="title" required maxLength={150} placeholder="Quiz : nombres décimaux" />
      </label>
      <label>
        Durée en minutes (vide = sans limite)
        <input name="time_limit_minutes" type="number" min={1} max={600} />
      </label>
      <label>
        Tentatives autorisées
        <select name="max_attempts" defaultValue="1">
          <option value="1">1</option>
          <option value="2">2</option>
          <option value="3">3</option>
          <option value="0">Illimitées</option>
        </select>
      </label>
      <label>
        Note sur
        <input name="max_score" type="number" min={1} max={100} step="0.5" defaultValue={20} required />
      </label>
      <label>
        Ouverture (facultatif)
        <input name="opens_at" type="datetime-local" />
      </label>
      <label>
        Fermeture (facultatif)
        <input name="closes_at" type="datetime-local" aria-describedby="quiz-close-hint" />
        <small id="quiz-close-hint" className="muted">
          Sans date de fermeture, le quiz n'apparaît pas dans le calendrier des élèves.
        </small>
      </label>
      <label>
        Consignes (facultatif)
        <textarea name="description" rows={3} maxLength={5000} />
      </label>
      <label className="check">
        <input type="checkbox" name="show_answers" defaultChecked />
        Montrer la correction à la fin
      </label>
      <label className="check">
        <input type="checkbox" name="shuffle_questions" />
        Mélanger les questions
      </label>
      <label className="check">
        <input type="checkbox" name="counts_in_grades" checked={counts} onChange={(e) => setCounts(e.target.checked)} />
        Compte dans les notes (meilleure tentative)
      </label>
      {counts && (
        <>
          <label>
            Trimestre
            <select name="term" defaultValue="1">
              <option value="1">1er trimestre</option>
              <option value="2">2e trimestre</option>
              <option value="3">3e trimestre</option>
            </select>
          </label>
          <label>
            Coefficient
            <input name="coefficient" type="number" min={0.5} max={10} step="0.5" defaultValue={1} />
          </label>
        </>
      )}
    </ActionForm>
  );
}
