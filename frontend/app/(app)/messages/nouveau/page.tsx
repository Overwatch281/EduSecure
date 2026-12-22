import Link from "next/link";

import { ActionForm } from "@/components/ActionForm";
import { RecipientPicker } from "@/components/RecipientPicker";
import { apiGet, getMe } from "@/lib/api";
import type { Contact } from "@/lib/messages";

import { searchContacts, sendMessage } from "../actions";

export default async function NewMessagePage({
  searchParams,
}: {
  searchParams: Promise<{ to?: string; sujet?: string }>;
}) {
  const { to, sujet } = await searchParams;
  const ids = (to ?? "")
    .split(",")
    .filter((v) => /^\d+$/.test(v))
    .slice(0, 50);
  const me = await getMe();
  const family = me.role === "STUDENT" || me.role === "PARENT";
  const initial = ids.length ? await apiGet<Contact[]>(`conversations/contacts/?ids=${ids.join(",")}`) : [];

  return (
    <>
      <p className="breadcrumb">
        <Link href="/messages">Messages</Link>
      </p>
      <h1>Nouveau message</h1>
      <p className="muted">Les messages sont privés : seuls les participants de la conversation peuvent les lire.</p>
      <ActionForm action={sendMessage} submitLabel="Envoyer" resetOnSuccess={false}>
        <RecipientPicker
          initial={initial}
          search={searchContacts}
          placeholder={family ? "Nom d'un enseignant ou de la direction" : undefined}
        />
        <label>
          Objet
          <input name="subject" required maxLength={150} defaultValue={sujet?.slice(0, 150)} />
        </label>
        <label>
          Message
          <textarea name="body" required rows={8} maxLength={10000} />
        </label>
      </ActionForm>
    </>
  );
}
