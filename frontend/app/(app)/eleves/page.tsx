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

export default async function StudentsPage({ searchParams }: { searchParams: Promise<{ q?: string }> }) {
  const { q = "" } = await searchParams;
  const query = q ? `?search=${encodeURIComponent(q)}` : "";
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
        <input name="q" defaultValue={q} placeholder="Nom, prénom ou matricule" aria-label="Rechercher un élève" />
        <button type="submit">Rechercher</button>
      </form>
      <p className="muted">{data.count} élève(s)</p>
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
