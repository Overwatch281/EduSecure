import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { deleteDocument, uploadDocument } from "./actions";

type Doc = {
  id: number;
  student_name: string;
  title: string;
  category_label: string;
  original_name: string;
  size: number;
  visible_to_family: boolean;
  uploaded_by_name: string | null;
  created_at: string;
};
type Student = {
  id: number;
  first_name: string;
  last_name: string;
  is_active: boolean;
};

const CATEGORIES = [
  ["CERTIFICATE", "Certificat"],
  ["JUSTIFICATION", "Justificatif d'absence"],
  ["REPORT", "Bulletin"],
  ["ADMINISTRATIVE", "Pièce administrative"],
  ["OTHER", "Autre"],
];

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} Ko` : `${(bytes / 1024 / 1024).toFixed(1)} Mo`;
}

export default async function DocumentsPage({
  searchParams,
}: {
  searchParams: Promise<{ eleve?: string; erreur?: string }>;
}) {
  const { eleve = "", erreur } = await searchParams;
  const me = await getMe();
  const staff = isStaff(me.role);
  const family = me.role === "PARENT";
  const canUpload = staff || me.role === "TEACHER" || family;
  const filter = /^\d+$/.test(eleve) ? `&student=${eleve}` : "";

  const [docs, students] = await Promise.all([
    apiGet<Page<Doc>>(`documents/?page_size=200${filter}`),
    apiGet<Page<Student>>("students/?page_size=200"),
  ]);
  const activeStudents = students.results.filter((s) => s.is_active);

  return (
    <>
      <h1>Documents</h1>
      {erreur && (
        <p className="error" role="alert">
          Ce document n&apos;existe pas ou vous n&apos;avez pas le droit de l&apos;ouvrir.
        </p>
      )}

      {canUpload && activeStudents.length > 0 && (
        <>
          <h2>{family ? "Déposer un justificatif" : "Déposer un document"}</h2>
          <ActionForm action={uploadDocument} submitLabel="Déposer">
            <label>
              Élève
              <select
                name="student"
                required
                defaultValue={eleve || (activeStudents.length === 1 ? activeStudents[0].id : "")}
              >
                <option value="" disabled>
                  Choisir
                </option>
                {activeStudents.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.last_name.toUpperCase()} {s.first_name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Titre
              <input name="title" required maxLength={150} placeholder={family ? "Certificat médical" : ""} />
            </label>
            {family ? (
              <input type="hidden" name="is_family" value="1" />
            ) : (
              <>
                <label>
                  Catégorie
                  <select name="category" defaultValue="OTHER">
                    {CATEGORIES.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
                <label
                  style={{
                    flexDirection: "row",
                    alignItems: "center",
                    gap: "0.5rem",
                  }}
                >
                  <input type="checkbox" name="visible_to_family" defaultChecked />
                  Visible par la famille
                </label>
              </>
            )}
            <label>
              Fichier (PDF, JPEG ou PNG, 5 Mo maximum)
              <input
                name="file"
                type="file"
                required
                accept=".pdf,.jpg,.jpeg,.png,application/pdf,image/jpeg,image/png"
              />
            </label>
          </ActionForm>
        </>
      )}

      {activeStudents.length > 1 && (
        <form className="search">
          <select name="eleve" defaultValue={eleve} aria-label="Filtrer par élève">
            <option value="">Tous les élèves</option>
            {activeStudents.map((s) => (
              <option key={s.id} value={s.id}>
                {s.last_name.toUpperCase()} {s.first_name}
              </option>
            ))}
          </select>
          <button type="submit">Filtrer</button>
        </form>
      )}

      <p className="muted">{docs.count} {docs.count > 1 ? "documents" : "document"}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Élève</th>
              <th>Titre</th>
              <th>Catégorie</th>
              <th>Fichier</th>
              {!family && me.role !== "STUDENT" && <th>Famille</th>}
              <th>Déposé par</th>
              {staff && <th></th>}
            </tr>
          </thead>
          <tbody>
            {docs.results.map((d) => (
              <tr key={d.id}>
                <td>{new Date(d.created_at).toLocaleDateString("fr-FR")}</td>
                <td>{d.student_name}</td>
                <td>{d.title}</td>
                <td>{d.category_label}</td>
                <td>
                  <a href={`/api/documents/${d.id}/download`}>{d.original_name}</a>{" "}
                  <span className="muted">({formatSize(d.size)})</span>
                </td>
                {!family && me.role !== "STUDENT" && <td>{d.visible_to_family ? "Visible" : "Masqué"}</td>}
                <td>{d.uploaded_by_name ?? "—"}</td>
                {staff && (
                  <td>
                    <ActionForm
                      action={deleteDocument}
                      submitLabel="Supprimer"
                      confirmLabel="Confirmer la suppression"
                      className="inline-form"
                    >
                      <input type="hidden" name="id" value={d.id} />
                    </ActionForm>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
