import Link from "next/link";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

import { createSlot, deleteSlot } from "./actions";

type Slot = {
  id: number;
  class_name: string;
  subject_name: string;
  teacher_name: string | null;
  weekday: number;
  start_time: string;
  end_time: string;
  room: string;
};
type SchoolClass = { id: number; name: string };
type Subject = { id: number; name: string };
type Teacher = { id: number; full_name: string };

const DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi"];
const hhmm = (t: string) => t.slice(0, 5);

export default async function TimetablePage({
  searchParams,
}: {
  searchParams: Promise<{ classe?: string; vue?: string }>;
}) {
  const { classe, vue } = await searchParams;
  const me = await getMe();
  const staff = isStaff(me.role);
  const classes = await apiGet<Page<SchoolClass>>("classes/?page_size=200");

  const mine = me.role === "TEACHER" && vue !== "classe";
  const selected =
    classe && classes.results.some((c) => String(c.id) === classe) ? classe : String(classes.results[0]?.id ?? "");
  const query = mine ? "mine=true" : `school_class=${selected}`;

  const [slots, subjects, teachers] = await Promise.all([
    selected || mine ? apiGet<Page<Slot>>(`timetable/?${query}&page_size=200`) : null,
    staff ? apiGet<Page<Subject>>("subjects/?page_size=200") : null,
    staff ? apiGet<Page<Teacher>>("teachers/?page_size=200") : null,
  ]);
  const byDay = DAYS.map((_, i) => (slots?.results ?? []).filter((s) => s.weekday === i + 1));
  const days = byDay[5].length ? DAYS : DAYS.slice(0, 5);

  return (
    <>
      <h1>Emploi du temps</h1>

      <div className="search">
        {me.role === "TEACHER" && (
          <>
            <Link href="?vue=moi" className={mine ? "button" : undefined} aria-current={mine ? "page" : undefined}>
              Mon emploi du temps
            </Link>
            <Link href="?vue=classe" className={!mine ? "button" : undefined} aria-current={!mine ? "page" : undefined}>
              Par classe
            </Link>
          </>
        )}
        {!mine && classes.results.length > 1 && (
          <form className="search" style={{ margin: 0 }}>
            {me.role === "TEACHER" && <input type="hidden" name="vue" value="classe" />}
            <select name="classe" defaultValue={selected} aria-label="Classe">
              {classes.results.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <button type="submit">Afficher</button>
          </form>
        )}
      </div>

      {!slots ? (
        <p className="muted">Aucune classe à afficher.</p>
      ) : (
        <div className="week" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(7.5rem, 1fr))` }}>
          {days.map((day, i) => (
            <div key={day} className="day">
              <h3>{day}</h3>
              {byDay[i].length === 0 && <p className="muted">—</p>}
              {byDay[i].map((s) => (
                <div key={s.id} className="slot">
                  <strong>
                    {hhmm(s.start_time)} – {hhmm(s.end_time)}
                  </strong>
                  <div>{s.subject_name}</div>
                  <div className="muted">
                    {mine ? s.class_name : (s.teacher_name ?? "Enseignant à définir")}
                    {s.room && (
                      <>
                        {" · "}
                        <span className="nowrap">{s.room}</span>
                      </>
                    )}
                  </div>
                  {staff && (
                    <ActionForm
                      action={deleteSlot}
                      submitLabel="Retirer"
                      confirmLabel="Confirmer"
                      className="inline-form"
                    >
                      <input type="hidden" name="id" value={s.id} />
                    </ActionForm>
                  )}
                </div>
              ))}
            </div>
          ))}
        </div>
      )}

      {staff && subjects && teachers && (
        <>
          <h2 style={{ marginTop: "2rem" }}>Ajouter un cours</h2>
          <ActionForm action={createSlot} submitLabel="Ajouter le créneau">
            <label>
              Classe
              <select name="school_class" required defaultValue={selected}>
                {classes.results.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Matière
              <select name="subject" required defaultValue="">
                <option value="" disabled>
                  Choisir
                </option>
                {subjects.results.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Enseignant
              <select name="teacher" defaultValue="">
                <option value="">À définir</option>
                {teachers.results.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.full_name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Jour
              <select name="weekday" defaultValue="1">
                {DAYS.map((d, i) => (
                  <option key={d} value={i + 1}>
                    {d}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Début
              <input name="start_time" type="time" required defaultValue="08:00" />
            </label>
            <label>
              Fin
              <input name="end_time" type="time" required defaultValue="10:00" />
            </label>
            <label>
              Salle
              <input name="room" maxLength={50} placeholder="Salle 12" />
            </label>
          </ActionForm>
        </>
      )}
    </>
  );
}
