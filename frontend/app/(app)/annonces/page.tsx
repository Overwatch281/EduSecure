import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { createAnnouncement, deleteAnnouncement } from "./actions";

type Announcement = {
  id: number;
  title: string;
  body: string;
  audience_label: string;
  class_name: string | null;
  author_name: string | null;
  created_at: string;
};
type SchoolClass = { id: number; name: string };

const AUDIENCES = [
  ["ALL", "Tout l'établissement"],
  ["STAFF", "Direction et administration"],
  ["TEACHERS", "Enseignants"],
  ["FAMILIES", "Élèves et parents"],
  ["CLASS", "Une classe"],
];

export default async function AnnouncementsPage() {
  const me = await getMe();
  const staff = isStaff(me.role);
  const canPublish = staff || me.role === "TEACHER";
  const [list, classes] = await Promise.all([
    apiGet<Page<Announcement>>("announcements/?page_size=100"),
    canPublish ? apiGet<Page<SchoolClass>>("classes/?page_size=200") : Promise.resolve(null),
  ]);
  const audiences = staff ? AUDIENCES : AUDIENCES.filter(([value]) => value === "CLASS");

  return (
    <>
      <h1>Annonces</h1>
      {canPublish && (classes?.results.length || staff) ? (
        <>
          <h2>Publier une annonce</h2>
          {!staff && <p className="muted">En tant qu&apos;enseignant, vous écrivez aux élèves, parents et enseignants d&apos;une de vos classes.</p>}
          <ActionForm action={createAnnouncement} submitLabel="Publier">
            <label>
              Titre
              <input name="title" required maxLength={150} />
            </label>
            <label>
              Message
              <textarea name="body" required rows={4} maxLength={5000} />
            </label>
            <label>
              Destinataires
              <select name="audience" defaultValue={staff ? "ALL" : "CLASS"}>
                {audiences.map(([value, label]) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Classe (si « Une classe »)
              <select name="school_class" defaultValue="">
                <option value="">—</option>
                {classes?.results.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          </ActionForm>
        </>
      ) : null}

      <h2>Toutes les annonces</h2>
      {list.results.length === 0 ? (
        <p className="muted">Aucune annonce.</p>
      ) : (
        list.results.map((a) => (
          <article key={a.id} className="announcement">
            <strong>{a.title}</strong>{" "}
            <span className="muted">
              · {new Date(a.created_at).toLocaleDateString("fr-FR")} · {a.class_name ?? a.audience_label}
              {a.author_name && ` · ${a.author_name}`}
            </span>
            <p style={{ whiteSpace: "pre-line" }}>{a.body}</p>
            {staff && (
              <ActionForm action={deleteAnnouncement} submitLabel="Supprimer" confirmLabel="Confirmer la suppression" className="inline-form discreet">
                <input type="hidden" name="id" value={a.id} />
              </ActionForm>
            )}
          </article>
        ))
      )}
    </>
  );
}
