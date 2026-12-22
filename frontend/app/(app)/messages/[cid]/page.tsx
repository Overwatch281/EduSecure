import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet } from "@/lib/api";
import { fmtDateTime } from "@/lib/courses";
import type { Conversation } from "@/lib/messages";

import { archiveConversation, replyMessage } from "../actions";

export default async function ConversationPage({ params }: { params: Promise<{ cid: string }> }) {
  const { cid } = await params;
  if (!/^\d+$/.test(cid)) notFound();
  const c = await apiGet<Conversation>(`conversations/${cid}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });

  return (
    <>
      <p className="breadcrumb">
        <Link href={c.archived ? "/messages?archives=1" : "/messages"}>Messages</Link>
      </p>
      <div className="course-header">
        <div>
          <h1>{c.subject}</h1>
          <p className="muted">Avec {c.participants.join(", ") || "personne d'autre"}</p>
        </div>
        <div className="course-actions">
          <ActionForm
            action={archiveConversation}
            submitLabel={c.archived ? "Remettre dans la boîte" : "Archiver"}
            className="inline-form"
          >
            <input type="hidden" name="conversation" value={c.id} />
            <input type="hidden" name="archived" value={c.archived ? "false" : "true"} />
          </ActionForm>
        </div>
      </div>
      <ol className="chat">
        {c.messages.map((m) => (
          <li key={m.id} className={m.mine ? "mine" : undefined}>
            <span className="chat-meta">
              {m.mine ? "Vous" : m.sender_name} · {fmtDateTime(m.created_at)}
            </span>
            <div className="chat-bubble">{m.body}</div>
          </li>
        ))}
      </ol>
      <section className="admin-section">
        <ActionForm action={replyMessage} submitLabel="Envoyer">
          <input type="hidden" name="conversation" value={c.id} />
          <label>
            Votre réponse
            <textarea name="body" required rows={4} maxLength={10000} />
          </label>
        </ActionForm>
      </section>
    </>
  );
}
