import { apiGet, type Page } from "@/lib/api";

type Absence = {
  id: number;
  student_name: string;
  class_name: string | null;
  date: string;
  kind_label: string;
  period: string;
  is_justified: boolean;
  reason: string;
};

export default async function AbsencesPage({ searchParams }: { searchParams: Promise<{ justified?: string }> }) {
  const { justified = "" } = await searchParams;
  const filter = justified === "true" || justified === "false" ? `?justified=${justified}` : "";
  const data = await apiGet<Page<Absence>>(`absences/${filter}`);

  return (
    <>
      <h1>Absences et retards</h1>
      <form className="search">
        <select name="justified" defaultValue={justified} aria-label="Filtrer">
          <option value="">Toutes</option>
          <option value="false">Non justifiées</option>
          <option value="true">Justifiées</option>
        </select>
        <button type="submit">Filtrer</button>
      </form>
      <p className="muted">{data.count} enregistrement(s)</p>
      <table>
        <thead>
          <tr>
            <th>Date</th>
            <th>Élève</th>
            <th>Classe</th>
            <th>Type</th>
            <th>Créneau</th>
            <th>Justification</th>
          </tr>
        </thead>
        <tbody>
          {data.results.map((a) => (
            <tr key={a.id}>
              <td>{new Date(a.date).toLocaleDateString("fr-FR")}</td>
              <td>{a.student_name}</td>
              <td>{a.class_name ?? "—"}</td>
              <td>{a.kind_label}</td>
              <td>{a.period || "—"}</td>
              <td>{a.is_justified ? `Justifiée${a.reason ? ` (${a.reason})` : ""}` : "Non justifiée"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
