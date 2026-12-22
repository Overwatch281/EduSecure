"use client";

import { useState } from "react";

import { ActionForm } from "@/components/ActionForm";
import type { ActionState } from "@/lib/api";

export function BadgeForm({
  course,
  action,
}: {
  course: number;
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
}) {
  const [criterion, setCriterion] = useState("COMPLETION");
  return (
    <ActionForm action={action} submitLabel="Créer le badge">
      <input type="hidden" name="course" value={course} />
      <label>
        Nom du badge
        <input name="name" required maxLength={100} placeholder="As des fractions" />
      </label>
      <label>
        Description (facultatif)
        <input name="description" maxLength={300} />
      </label>
      <label>
        Icône
        <select name="icon" defaultValue="star">
          <option value="star">Étoile</option>
          <option value="medal">Médaille</option>
          <option value="trophy">Trophée</option>
          <option value="rocket">Fusée</option>
          <option value="book">Livre</option>
          <option value="lightbulb">Ampoule</option>
        </select>
      </label>
      <label>
        Comment l'obtenir
        <select name="criterion" value={criterion} onChange={(e) => setCriterion(e.target.value)}>
          <option value="COMPLETION">Automatiquement, quand le cours est terminé (100 %)</option>
          <option value="AVERAGE">Automatiquement, à partir d'une moyenne du cours</option>
          <option value="MANUAL">Attribué à la main par l'enseignant</option>
        </select>
      </label>
      {criterion === "AVERAGE" && (
        <label>
          Moyenne minimale sur 20
          <input name="threshold" type="number" min={0} max={20} step="0.5" defaultValue={14} required />
        </label>
      )}
      <label className="check">
        <input type="checkbox" name="is_certificate" />
        Donne un certificat imprimable (avec QR code de vérification)
      </label>
    </ActionForm>
  );
}
