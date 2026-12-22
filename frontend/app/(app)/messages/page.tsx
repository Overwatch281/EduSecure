import { PenSquare } from "lucide-react";
import Link from "next/link";

import { apiGet, type Page } from "@/lib/api";
import { fmtDateTime } from "@/lib/courses";
import type { ConversationSummary } from "@/lib/messages";

export default async function MessagesPage({ searchParams }: { searchParams: Promise<{ archives?: string }> }) {
  const archived = (await searchParams).archives === "1";
  const inbox = await apiGet<Page<ConversationSummary>>(`conversations/?page_size=100${archived ? "&archived=1" : ""}`);

  return (
    <>
      <div className="course-header">
        <div>
          <h1>Messages</h1>
          <p className="muted">Échanges privés avec l'équipe pédagogique, les élèves et les familles.</p>
        </div>
        <div className="course-actions">
          <Link className="button" href="/messages/nouveau">
            <PenSquare size={16} aria-hidden="true" /> Nouveau message
          </Link>
        </div>
      </div>
      <nav className="tabs" aria-label="Dossiers">
        <Link href="/messages" aria-current={archived ? undefined : "page"}>
          Boîte de réception
        </Link>
        <Link href="/messages?archives=1" aria-current={archived ? "page" : undefined}>
          Archivées
        </Link>
      </nav>
      {inbox.results.length === 0 ? (
        <p className="empty">{archived ? "Aucune conversation archivée." : "Aucun message pour l'instant."}</p>
      ) : (
        <ul className="inbox card">
          {inbox.results.map((c) => (
            <li key={c.id} className={c.unread ? "unread" : undefined}>
              <Link href={`/messages/${c.id}`}>
                <span className="inbox-top">
                  <span className="inbox-who">{c.participants.join(", ") || "Vous seul"}</span>
                  {c.last_message_at && <span className="muted">{fmtDateTime(c.last_message_at)}</span>}
                </span>
                <span className="inbox-subject">
                  {c.unread && <span className="sr-only">Non lu : </span>}
                  {c.subject}
                </span>
                {c.last_message && (
                  <span className="muted inbox-excerpt">
                    {c.last_message.sender_name} : {c.last_message.excerpt}
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
