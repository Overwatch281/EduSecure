import { Upload } from "lucide-react";
import Link from "next/link";

import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

type Student = {
  id: number;
  registration_number: string;
  first_name: string;
  last_name: string;
  birth_date: string;
  class_name: string | null;
  is_active: boolean;
};

export default async function StudentsPage({
  searchParams,
}: {
  searchParams: Promise<{ q?: string; classe?: string }>;
}) {
  const { q = "", classe = "" } = await searchParams;
  const classId = /^\d+$/.test(classe) ? classe : "";
  const params = new URLSearchParams();
  if (q) params.set("search", q);
  if (classId) params.set("school_class", classId);
  const query = params.size ? `?${params}` : "";
  const [me, data] = await Promise.all([getMe(), apiGet<Page<Student>>(`students/${query}`)]);

  return (
    <>
      <div className="toolbar">
        <h1>Élèves</h1>
        {isStaff(me.role) && (
          <div className="toolbar-actions">
            <Link className="button secondary" href="/eleves/importer">
              <Upload size={17} aria-hidden="true" /> Importer
            </Link>
            <Link className="button" href="/eleves/nouveau">
              Ajouter un élève
            </Link>
          </div>
        )}
      </div>
      <form className="search">
        {classId && <input type="hidden" name="classe" value={classId} />}
        <input name="q" defaultValue={q} placeholder="Nom, prénom ou matricule" aria-label="Rechercher un élève" />
        <button type="submit">Rechercher</button>
      </form>
      <p className="muted">
        {data.count} élève(s)
        {classId && (
          <>
            {" "}
            dans la classe {data.results[0]?.class_name ?? "choisie"} · <Link href="/eleves">Toutes les classes</Link>
          </>
        )}
      </p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Matricule</th>
              <th>Nom</th>
              <th>Prénom</th>
              <th>Date de naissance</th>
              <th>Classe</th>
              <th>Statut</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((s) => (
              <tr key={s.id}>
                <td>{s.registration_number}</td>
                <td>{s.last_name}</td>
                <td>{s.first_name}</td>
                <td>{new Date(s.birth_date).toLocaleDateString("fr-FR")}</td>
                <td>{s.class_name ?? "—"}</td>
                <td>{s.is_active ? "Actif" : "Inactif"}</td>
                <td>
                  <Link href={`/eleves/${s.id}`}>Bulletin</Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
