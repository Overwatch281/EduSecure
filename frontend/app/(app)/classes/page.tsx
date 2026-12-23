import Link from "next/link";

import { apiGet, type Page } from "@/lib/api";

type SchoolClass = {
  id: number;
  name: string;
  level: string;
  school_year_label: string;
  program_name: string | null;
  capacity: number | null;
  student_count: number;
};

export default async function ClassesPage() {
  const data = await apiGet<Page<SchoolClass>>("classes/");

  return (
    <>
      <h1>Classes</h1>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Classe</th>
              <th>Niveau</th>
              <th>Année</th>
              <th>Formation</th>
              <th>Effectif</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((c) => (
              <tr key={c.id}>
                <td>
                  <Link href={`/eleves?classe=${c.id}`}>{c.name}</Link>
                </td>
                <td>{c.level}</td>
                <td>{c.school_year_label}</td>
                <td>{c.program_name ?? "—"}</td>
                <td>
                  {c.student_count}
                  {c.capacity ? ` / ${c.capacity}` : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
