import { Lock, MessagesSquare, Pin } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet, getMe, type Page } from "@/lib/api";
import { fmtDateTime, type Course, type Discussion } from "@/lib/courses";

import { createDiscussion } from "../../forum-actions";

export default async function ForumPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const [me, course] = await Promise.all([
    getMe(),
    apiGet<Course>(`courses/${id}/`).catch((e) => {
      if (e instanceof ApiError && e.status === 404) notFound();
      throw e;
    }),
  ]);
  const discussions = await apiGet<Page<Discussion>>(`forum-discussions/?course=${id}&page_size=100`);
  const canWrite = me.role !== "PARENT";

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link>
      </p>
      <h1>Forum</h1>
      <p className="muted">
        {course.title} · {course.class_name}.{" "}
        {canWrite
          ? "Posez vos questions et entraidez-vous ; l'enseignant suit les échanges."
          : "Vous pouvez lire les échanges de la classe."}
      </p>

      {canWrite && (
        <details className="editor" open={discussions.results.length === 0}>
          <summary>Nouvelle discussion</summary>
          <ActionForm action={createDiscussion} submitLabel="Publier">
            <input type="hidden" name="course" value={course.id} />
            <label>
              Sujet
              <input name="title" required maxLength={150} placeholder="Question sur l'exercice 3" />
            </label>
            <label>
              Message
              <textarea name="body" required rows={5} maxLength={10000} />
            </label>
          </ActionForm>
        </details>
      )}

      {discussions.results.length === 0 ? (
        <p className="empty">Aucune discussion pour l'instant.</p>
      ) : (
        <ul className="discussion-list card">
          {discussions.results.map((d) => (
            <li key={d.id}>
              <span className="resource-icon kind-forum" aria-hidden="true">
                <MessagesSquare size={18} />
              </span>
              <div className="resource-body">
                <Link href={`/cours/${course.id}/forum/${d.id}`}>
                  {d.is_pinned && <Pin size={14} className="inline-icon" aria-label="Épinglée" />}
                  {d.is_locked && <Lock size={14} className="inline-icon" aria-label="Fermée" />}
                  {d.title}
                </Link>
                <span className="muted resource-info">
                  {d.author_name} · {d.reply_count} réponse{d.reply_count > 1 ? "s" : ""} · dernier message le{" "}
                  {fmtDateTime(d.last_post_at)}
                </span>
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
