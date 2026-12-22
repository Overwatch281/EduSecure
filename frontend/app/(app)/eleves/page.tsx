import Link from "next/link";

import { apiGet, type Page } from "@/lib/api";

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
  const data = await apiGet<Page<Student>>(`students/${query}`);

  return (
    <>
      <h1>Élèves</h1>
      <form className="search">
        <input name="q" defaultValue={q} placeholder="Nom, prénom ou matricule" aria-label="Rechercher un élève" />
        <button type="submit">Rechercher</button>
      </form>
      <p className="muted">{data.count} élève(s)</p>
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
    </>
  );
}
