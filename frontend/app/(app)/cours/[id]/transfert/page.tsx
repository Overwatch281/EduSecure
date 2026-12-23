import { Download } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet, type Page } from "@/lib/api";
import type { Course } from "@/lib/courses";

import { copyCourse, importCourse } from "../../actions";

export default async function TransferPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const course = await apiGet<Course & { can_edit: boolean }>(`courses/${id}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  if (!course.can_edit) notFound();
  const others = (await apiGet<Page<Course & { can_edit: boolean }>>("courses/?page_size=200")).results.filter(
    (c) => c.id !== course.id && c.can_edit,
  );

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <h1>Importer et exporter</h1>
      <p className="muted">
        Réutilisez un cours d'une année sur l'autre ou partagez-le avec un collègue. Seul le contenu pédagogique est
        copié (chapitres, ressources et fichiers, devoirs, quiz, badges) : jamais les rendus, notes ou tentatives des
        élèves.
      </p>

      <section className="admin-section">
        <h2>Exporter ce cours</h2>
        <p>
          Télécharge une archive .zip que vous pourrez importer dans un autre cours, ici ou dans un autre établissement.
        </p>
        <a className="button secondary" href={`/api/courses/${course.id}/export`} download>
          <Download size={16} aria-hidden="true" /> Télécharger l'archive du cours
        </a>
      </section>

      <section className="admin-section">
        <h2>Importer une archive</h2>
        <p>
          Le contenu est ajouté à la suite des chapitres existants. Les devoirs et quiz importés sont masqués aux élèves
          pour que vous vérifiiez leurs dates avant de les ouvrir.
        </p>
        <ActionForm action={importCourse} submitLabel="Importer">
          <input type="hidden" name="course" value={course.id} />
          <label>
            Archive de cours EduSecure (.zip, 50 Mo au plus)
            <input type="file" name="archive" accept=".zip,application/zip" required />
          </label>
        </ActionForm>
      </section>

      {others.length > 0 && (
        <section className="admin-section">
          <h2>Copier un autre de vos cours</h2>
          <p>Par exemple le même cours dans une autre classe du même niveau.</p>
          <ActionForm action={copyCourse} submitLabel="Copier dans ce cours" confirmLabel="Confirmer la copie">
            <input type="hidden" name="course" value={course.id} />
            <label>
              Cours à copier
              <select name="source" required defaultValue="">
                <option value="" disabled>
                  Choisir un cours
                </option>
                {others.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.title} · {c.class_name}
                  </option>
                ))}
              </select>
            </label>
          </ActionForm>
        </section>
      )}
    </>
  );
}
