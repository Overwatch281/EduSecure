import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet, getMe } from "@/lib/api";
import type { CourseDetail } from "@/lib/courses";

import { completeResource } from "../../../actions";

/** Page de texte d'un cours. Le contenu est affiché comme du texte brut (aucun HTML interprété). */
export default async function CourseTextPage({ params }: { params: Promise<{ id: string; rid: string }> }) {
  const { id, rid } = await params;
  if (!/^\d+$/.test(id) || !/^\d+$/.test(rid)) notFound();
  const me = await getMe();
  const course = await apiGet<CourseDetail>(`courses/${id}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const sections = course.sections;
  const section = sections.find((s) => s.resources.some((r) => r.id === Number(rid)));
  const page = section?.resources.find((r) => r.id === Number(rid));
  if (!section || !page || page.kind !== "PAGE") notFound();

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link> / {section.title}
      </p>
      <h1>{page.title}</h1>
      {page.description && <p className="muted">{page.description}</p>}
      <article className="card page-content">{page.body}</article>
      <div className="toolbar">
        <Link href={`/cours/${course.id}`}>← Retour au cours</Link>
        {me.role === "STUDENT" && (
          <ActionForm
            action={completeResource}
            submitLabel={page.completed ? "Terminé ✓ (annuler)" : "Marquer comme terminé"}
            className="inline-form"
          >
            <input type="hidden" name="id" value={page.id} />
            <input type="hidden" name="done" value={page.completed ? "false" : "true"} />
          </ActionForm>
        )}
      </div>
    </>
  );
}
