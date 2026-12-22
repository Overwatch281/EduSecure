"use client";

import { useState } from "react";

import { ActionForm } from "@/components/ActionForm";
import type { ActionState } from "@/lib/api";

/** Création d'un devoir ; les champs du carnet de notes n'apparaissent que si le devoir compte. */
export function AssignmentForm({
  section,
  action,
}: {
  section: number;
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
}) {
  const [counts, setCounts] = useState(false);
  return (
    <ActionForm action={action} submitLabel="Créer le devoir">
      <input type="hidden" name="section" value={section} />
      <label>
        Titre
        <input name="title" required maxLength={150} placeholder="Exercices page 12" />
      </label>
      <label>
        Consigne (obligatoire)
        <textarea name="instructions" required rows={5} maxLength={20000} />
      </label>
      <label>
        Date limite
        <input name="due_at" type="datetime-local" required />
      </label>
      <label>
        Barème
        <input name="max_score" type="number" min={1} max={100} step="0.5" defaultValue={20} required />
      </label>
      <label className="check">
        <input type="checkbox" name="allow_late" defaultChecked />
        Accepter les rendus en retard
      </label>
      <label className="check">
        <input type="checkbox" name="counts_in_grades" checked={counts} onChange={(e) => setCounts(e.target.checked)} />
        Compte dans les notes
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
