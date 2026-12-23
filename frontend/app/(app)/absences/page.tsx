import { CircleCheck, Plus, Trash2, TriangleAlert, UserX } from "lucide-react";
import Link from "next/link";

import { ActionForm } from "@/components/ActionForm";
import { Stat } from "@/components/Stat";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { deleteAbsence, justifyAbsence, recordAbsence } from "./actions";

type Absence = {
  id: number;
  student_name: string;
  class_name: string | null;
  date: string;
  kind: string;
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

  const [data, pending, all, students, subjects] = await Promise.all([
    apiGet<Page<Absence>>(`absences/${filter}`),
    apiGet<Page<Absence>>("absences/?justified=false&page_size=1"),
    apiGet<Page<Absence>>("absences/?page_size=1"),
    canRecord ? apiGet<Page<Student>>("students/?page_size=200") : null,
    canRecord ? apiGet<Page<Subject>>("subjects/?page_size=200") : null,
  ]);
  const today = new Date().toISOString().slice(0, 10);
  const tabs = [
    { value: "", label: "Toutes", count: all.count },
    { value: "false", label: "À justifier", count: pending.count },
    { value: "true", label: "Justifiées", count: all.count - pending.count },
  ];

  return (
    <>
      <h1>Absences et retards</h1>
      <div className="cards">
        <Stat value={all.count} label="enregistrement(s)" icon={UserX} />
        <Stat
          value={pending.count}
          label="à justifier"
          icon={TriangleAlert}
          tone={pending.count ? "amber" : "teal"}
          href="?justified=false"
        />
        <Stat
          value={all.count - pending.count}
          label="justifiée(s)"
          icon={CircleCheck}
          tone="teal"
          href="?justified=true"
        />
      </div>

      {canRecord && students && subjects && (
        <details className="editor create-panel">
          <summary>
            <Plus size={18} aria-hidden="true" /> Signaler une absence ou un retard
          </summary>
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
        </details>
      )}

      <nav className="tabs" aria-label="Filtrer les absences">
        {tabs.map((t) => (
          <Link
            key={t.value}
            href={t.value ? `?justified=${t.value}` : "/absences"}
            aria-current={justified === t.value ? "page" : undefined}
          >
            {t.label} <span className="tab-count">{t.count}</span>
          </Link>
        ))}
      </nav>
      {data.results.length === 0 ? (
        <p className="empty">
          {justified === "false" ? "Aucune absence à justifier." : "Aucune absence ni retard enregistré."}
        </p>
      ) : (
        <div className="table-wrap">
          <table className="card-table">
            <thead>
              <tr>
                <th>Date</th>
                <th>Élève</th>
                <th>Classe</th>
                <th>Type</th>
                <th>Créneau</th>
                <th>Justification</th>
                {staff && (
                  <th>
                    <span className="sr-only">Actions</span>
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {data.results.map((a) => (
                <tr key={a.id}>
                  <td className="nowrap" data-label="Date">
                    {new Date(a.date).toLocaleDateString("fr-FR")}
                  </td>
                  <td className="ct-title" data-label="Élève">
                    {a.student_name}
                  </td>
                  <td data-label="Classe">{a.class_name ?? "—"}</td>
                  <td data-label="Type">
                    <span className={a.kind === "LATE" ? "status-chip is-late" : "status-chip is-absent"}>
                      {a.kind_label}
                    </span>
                  </td>
                  <td data-label="Créneau">{a.period || "—"}</td>
                  <td data-label="Justification">
                    {a.is_justified ? (
                      <span>
                        <span className="status-chip is-ok">Justifiée</span>
                        {a.reason && <span className="muted"> {a.reason}</span>}
                      </span>
                    ) : staff ? (
                      <ActionForm action={justifyAbsence} submitLabel="Justifier" className="inline-form">
                        <input type="hidden" name="id" value={a.id} />
                        <input name="reason" placeholder="Motif" aria-label="Motif" required maxLength={255} />
                      </ActionForm>
                    ) : (
                      <span className="status-chip is-pending">À justifier</span>
                    )}
                  </td>
                  {staff && (
                    <td data-label="">
                      <ActionForm
                        action={deleteAbsence}
                        submitLabel={<Trash2 size={15} aria-hidden="true" />}
                        submitAriaLabel={`Supprimer l'enregistrement du ${new Date(a.date).toLocaleDateString("fr-FR")} (${a.student_name})`}
                        confirmLabel="Supprimer"
                        className="inline-form icon-form row-delete"
                      >
                        <input type="hidden" name="id" value={a.id} />
                      </ActionForm>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
