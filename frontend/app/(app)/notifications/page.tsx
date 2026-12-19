import Link from "next/link";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, type Page } from "@/lib/api";

import { markAllRead, markRead } from "./actions";

type Notification = { id: number; title: string; body: string; link: string; is_read: boolean; created_at: string };

export default async function NotificationsPage({ searchParams }: { searchParams: Promise<{ filtre?: string }> }) {
  const { filtre } = await searchParams;
  const unreadOnly = filtre === "non-lues";
  const list = await apiGet<Page<Notification>>(`notifications/?page_size=100${unreadOnly ? "&unread=true" : ""}`);
  const unread = list.results.filter((n) => !n.is_read).length;

  return (
    <>
      <h1>Notifications</h1>
      <div className="inline-form" style={{ marginBottom: "1rem" }}>
        {unreadOnly ? <Link href="/notifications">Tout afficher</Link> : <Link href="/notifications?filtre=non-lues">Non lues seulement</Link>}
        {unread > 0 && (
          <ActionForm action={markAllRead} submitLabel="Tout marquer comme lu" className="inline-form">
            <span />
          </ActionForm>
        )}
      </div>
      {list.results.length === 0 ? (
        <p className="muted">Aucune notification.</p>
      ) : (
        <ul className="notifications">
          {list.results.map((n) => (
            <li key={n.id} className={n.is_read ? "read" : "unread"}>
              <div>
                <strong>{n.title}</strong>{" "}
                <span className="muted">· {new Date(n.created_at).toLocaleString("fr-FR", { dateStyle: "short", timeStyle: "short" })}</span>
                {n.body && <div>{n.body}</div>}
                {n.link?.startsWith("/") && <Link href={n.link}>Ouvrir</Link>}
              </div>
              {!n.is_read && (
                <ActionForm action={markRead} submitLabel="Marquer comme lu" className="inline-form">
                  <input type="hidden" name="id" value={n.id} />
                </ActionForm>
              )}
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
