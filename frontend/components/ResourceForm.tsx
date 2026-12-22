"use client";

import { useState } from "react";

import { ActionForm } from "@/components/ActionForm";
import type { ActionState } from "@/lib/api";

const ACCEPT = ".pdf,.jpg,.jpeg,.png,.docx,.xlsx,.pptx,.odt,.ods,.odp,.mp3,.mp4";

/** Ajout d'une ressource : les champs affichés dépendent du type (fichier, lien ou page). */
export function ResourceForm({
  section,
  action,
}: {
  section: number;
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
}) {
  const [kind, setKind] = useState("FILE");
  return (
    <ActionForm action={action} submitLabel="Ajouter">
      <input type="hidden" name="section" value={section} />
      <label>
        Type
        <select name="kind" aria-label="Type de ressource" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="FILE">Fichier (PDF, Word, PowerPoint, vidéo…)</option>
          <option value="LINK">Lien (site, vidéo en ligne)</option>
          <option value="PAGE">Page de texte</option>
        </select>
      </label>
      <label>
        Titre
        <input name="title" required maxLength={150} />
      </label>
      {kind === "FILE" && (
        <label>
          Fichier (50 Mo maximum)
          <input name="file" type="file" required accept={ACCEPT} />
        </label>
      )}
      {kind === "LINK" && (
        <label>
          Adresse
          <input name="url" type="url" required maxLength={500} placeholder="https://" />
        </label>
      )}
      {kind === "PAGE" && (
        <label>
          Contenu
          <textarea name="body" required rows={8} maxLength={50000} />
        </label>
      )}
      <label>
        Description (facultative)
        <input name="description" maxLength={2000} />
      </label>
    </ActionForm>
  );
}
