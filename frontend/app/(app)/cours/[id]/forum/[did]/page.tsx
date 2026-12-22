import { Lock, Pin } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet } from "@/lib/api";
import { fmtDateTime, type Course, type DiscussionDetail } from "@/lib/courses";

import { deleteDiscussion, deletePost, editPost, moderateDiscussion, replyDiscussion } from "../../../forum-actions";

export default async function DiscussionPage({ params }: { params: Promise<{ id: string; did: string }> }) {
  const { id, did } = await params;
  if (!/^\d+$/.test(id) || !/^\d+$/.test(did)) notFound();
  const missing = (e: unknown) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  };
  const [course, d] = await Promise.all([
    apiGet<Course>(`courses/${id}/`).catch(missing),
    apiGet<DiscussionDetail>(`forum-discussions/${did}/`).catch(missing),
  ]);
  if (d.course !== course.id) notFound();

  return (
    <>
      <p className="breadcrumb">
        <Link href="/cours">Cours</Link> / <Link href={`/cours/${course.id}`}>{course.title}</Link> /{" "}
        <Link href={`/cours/${course.id}/forum`}>Forum</Link>
      </p>
      <div className="course-header">
        <div>
          <h1>{d.title}</h1>
          <p className="muted">
            {d.is_pinned && (
              <>
                <Pin size={14} className="inline-icon" aria-hidden="true" /> Épinglée ·{" "}
              </>
            )}
            {d.is_locked && (
              <>
                <Lock size={14} className="inline-icon" aria-hidden="true" /> Fermée ·{" "}
              </>
            )}
            Lancée par {d.author_name} le {fmtDateTime(d.created_at)} · {d.reply_count} réponse
            {d.reply_count > 1 ? "s" : ""}
          </p>
        </div>
        {d.can_moderate && (
          <div className="course-actions">
            <ActionForm
              action={moderateDiscussion}
              submitLabel={d.is_pinned ? "Désépingler" : "Épingler"}
              className="inline-form"
            >
              <input type="hidden" name="id" value={d.id} />
              <input type="hidden" name="field" value="is_pinned" />
              <input type="hidden" name="value" value={d.is_pinned ? "false" : "true"} />
            </ActionForm>
            <ActionForm
              action={moderateDiscussion}
              submitLabel={d.is_locked ? "Rouvrir" : "Fermer la discussion"}
              className="inline-form"
            >
              <input type="hidden" name="id" value={d.id} />
              <input type="hidden" name="field" value="is_locked" />
              <input type="hidden" name="value" value={d.is_locked ? "false" : "true"} />
            </ActionForm>
            <ActionForm
              action={deleteDiscussion}
              submitLabel="Supprimer"
              confirmLabel="Confirmer la suppression"
              className="inline-form discreet"
            >
              <input type="hidden" name="id" value={d.id} />
              <input type="hidden" name="course" value={course.id} />
            </ActionForm>
          </div>
        )}
      </div>

      <ol className="post-list">
        {d.posts.map((p, i) => (
          <li key={p.id} className={`card post${i === 0 ? " first" : ""}`} id={`message-${p.id}`}>
            <header>
              <strong>{p.author_name}</strong>
              <span className="muted">
                {" "}
                · {p.author_role} · {fmtDateTime(p.created_at)}
                {p.edited_at && ` · modifié le ${fmtDateTime(p.edited_at)}`}
              </span>
            </header>
            <div className="post-body">{p.body}</div>
            {(p.can_edit || p.can_delete) && (
              <div className="row-actions">
                {p.can_edit && (
                  <details className="editor">
                    <summary>Modifier</summary>
                    <ActionForm action={editPost} submitLabel="Enregistrer" resetOnSuccess={false}>
                      <input type="hidden" name="id" value={p.id} />
                      <label>
                        Message
                        <textarea name="body" required rows={4} maxLength={10000} defaultValue={p.body} />
                      </label>
                    </ActionForm>
                  </details>
                )}
                {p.can_delete && (
                  <ActionForm
                    action={deletePost}
                    submitLabel="Supprimer"
                    confirmLabel="Confirmer la suppression"
                    className="inline-form discreet"
                  >
                    <input type="hidden" name="id" value={p.id} />
                  </ActionForm>
                )}
              </div>
            )}
          </li>
        ))}
      </ol>

      {d.is_locked && (
        <p className="notice">
          Cette discussion est fermée :{" "}
          {d.can_reply ? "seuls les enseignants peuvent encore y répondre." : "on ne peut plus y répondre."}
        </p>
      )}
      {d.can_reply && (
        <section className="admin-section">
          <h2>Répondre</h2>
          <ActionForm action={replyDiscussion} submitLabel="Publier la réponse">
            <input type="hidden" name="discussion" value={d.id} />
            <label>
              Votre réponse
              <textarea name="body" required rows={4} maxLength={10000} />
            </label>
          </ActionForm>
        </section>
      )}
    </>
  );
}
