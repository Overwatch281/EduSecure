import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { justifyAbsence, recordAbsence } from "./actions";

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
type Student = {
  id: number;
  first_name: string;
  last_name: string;
  class_name: string | null;
  is_active: boolean;
};
type Subject = { id: number; name: string };

export default async function AbsencesPage({ searchParams }: { searchParams: Promise<{ justified?: string }> }) {
  const { justified = "" } = await searchParams;
  const filter = justified === "true" || justified === "false" ? `?justified=${justified}` : "";
  const me = await getMe();
  const staff = isStaff(me.role);
  const canRecord = staff || me.role === "TEACHER";

  const [data, students, subjects] = await Promise.all([
    apiGet<Page<Absence>>(`absences/${filter}`),
    canRecord ? apiGet<Page<Student>>("students/?page_size=200") : null,
    canRecord ? apiGet<Page<Subject>>("subjects/?page_size=200") : null,
  ]);
  const today = new Date().toISOString().slice(0, 10);

  return (
    <>
      <h1>Absences et retards</h1>

      {canRecord && students && subjects && (
        <>
          <h2>Signaler une absence ou un retard</h2>
          <ActionForm action={recordAbsence} submitLabel="Enregistrer">
            <label>
              Élève
              <select name="student" required defaultValue="">
                <option value="" disabled>
                  Choisir
                </option>
                {students.results
                  .filter((s) => s.is_active)
                  .map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.last_name.toUpperCase()} {s.first_name} {s.class_name ? `(${s.class_name})` : ""}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Date
              <input name="date" type="date" required defaultValue={today} max={today} />
            </label>
            <label>
              Type
              <select name="kind" defaultValue="ABSENCE">
                <option value="ABSENCE">Absence</option>
                <option value="LATE">Retard</option>
              </select>
            </label>
            <label>
              Créneau
              <input name="period" placeholder="8h-10h" maxLength={50} />
            </label>
            <label>
              Matière
              <select name="subject" defaultValue="">
                <option value="">—</option>
                {subjects.results.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
          </ActionForm>
        </>
      )}

      <form className="search">
        <select name="justified" defaultValue={justified} aria-label="Filtrer">
          <option value="">Toutes</option>
          <option value="false">Non justifiées</option>
          <option value="true">Justifiées</option>
        </select>
        <button type="submit">Filtrer</button>
      </form>
      <p className="muted">{data.count} enregistrement(s)</p>
      <div className="table-wrap">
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
                <td>
                  {a.is_justified ? (
                    `Justifiée${a.reason ? ` (${a.reason})` : ""}`
                  ) : staff ? (
                    <ActionForm action={justifyAbsence} submitLabel="Justifier" className="inline-form">
                      <input type="hidden" name="id" value={a.id} />
                      <input name="reason" placeholder="Motif" aria-label="Motif" required maxLength={255} />
                    </ActionForm>
                  ) : (
                    "Non justifiée"
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
