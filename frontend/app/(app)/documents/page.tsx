import { Download, FileBadge, Eye, EyeOff, FileImage, FileText, Plus, Trash2 } from "lucide-react";

import Link from "next/link";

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
      {(family || me.role === "STUDENT") && activeStudents.length > 0 && (
        <section className="card cert-strip" aria-labelledby="cert-title">
          <span className="stat-icon tone-blue" aria-hidden="true">
            <FileBadge size={20} />
          </span>
          <div>
            <h2 id="cert-title">Certificat de scolarité</h2>
            <p className="muted">Disponible tout de suite, à imprimer ou enregistrer en PDF, vérifiable par QR code.</p>
          </div>
          <div className="toolbar-actions">
            {activeStudents.map((s) => (
              <Link key={s.id} className="button secondary" href={`/scolarite/${s.id}`}>
                {activeStudents.length > 1 ? s.first_name : "Obtenir le certificat"}
              </Link>
            ))}
          </div>
        </section>
      )}
      {erreur && (
        <p className="error" role="alert">
          Ce document n&apos;existe pas ou vous n&apos;avez pas le droit de l&apos;ouvrir.
        </p>
      )}

      {canUpload && activeStudents.length > 0 && (
        <details className="editor create-panel" open={family && docs.count === 0}>
          <summary>
            <Plus size={18} aria-hidden="true" /> {family ? "Déposer un justificatif" : "Déposer un document"}
          </summary>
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
                <label className="check">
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
        </details>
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

      <p className="muted">
        {docs.count} {docs.count > 1 ? "documents" : "document"}
      </p>
      {docs.results.length === 0 ? (
        <p className="empty">Aucun document pour l&apos;instant.</p>
      ) : (
        <ul className="doc-grid">
          {docs.results.map((d) => {
            const image = /\.(jpe?g|png)$/i.test(d.original_name);
            const Icon = image ? FileImage : FileText;
            return (
              <li key={d.id} className="card doc-card">
                <span className={image ? "doc-icon is-image" : "doc-icon is-pdf"} aria-hidden="true">
                  <Icon size={22} />
                </span>
                <div className="doc-body">
                  <strong className="doc-title">{d.title}</strong>
                  <span className="doc-meta">
                    {d.student_name} · {new Date(d.created_at).toLocaleDateString("fr-FR")}
                    {d.uploaded_by_name && <> · déposé par {d.uploaded_by_name}</>}
                  </span>
                  <span className="doc-tags">
                    <span className="kind-tag">{d.category_label}</span>
                    {!family && me.role !== "STUDENT" && (
                      <span className={d.visible_to_family ? "status-chip is-ok" : "status-chip is-muted"}>
                        {d.visible_to_family ? (
                          <Eye size={13} aria-hidden="true" />
                        ) : (
                          <EyeOff size={13} aria-hidden="true" />
                        )}
                        {d.visible_to_family ? "Visible par la famille" : "Masqué à la famille"}
                      </span>
                    )}
                  </span>
                </div>
                <div className="doc-actions">
                  <a className="button secondary" href={`/api/documents/${d.id}/download`} title={d.original_name}>
                    <Download size={16} aria-hidden="true" />
                    <span>
                      Télécharger <span className="muted">({formatSize(d.size)})</span>
                    </span>
                    <span className="sr-only"> {d.original_name}</span>
                  </a>
                  {staff && (
                    <ActionForm
                      action={deleteDocument}
                      submitLabel={<Trash2 size={16} aria-hidden="true" />}
                      submitAriaLabel={`Supprimer « ${d.title} »`}
                      confirmLabel="Supprimer"
                      className="inline-form icon-form"
                    >
                      <input type="hidden" name="id" value={d.id} />
                    </ActionForm>
                  )}
                </div>
              </li>
            );
          })}
        </ul>
      )}
    </>
  );
}
