import { Trash2 } from "lucide-react";

import { ActionForm } from "@/components/ActionForm";

import { deleteSlot } from "./actions";

export type Slot = {
  id: number;
  class_name: string;
  subject_name: string;
  teacher_name: string | null;
  weekday: number;
  start_time: string;
  end_time: string;
  room: string;
};

export const DAYS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi"];
const TONES = 8;
const hhmm = (t: string) => t.slice(0, 5);
const minutes = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3, 5));

/** Une couleur stable par matière, pour repérer d'un coup d'œil les cours de la semaine. */
function tone(subject: string) {
  let h = 0;
  for (const ch of subject) h = (h * 31 + ch.charCodeAt(0)) >>> 0;
  return `tone-${h % TONES}`;
}

function SlotBody({ s, mine, staff }: { s: Slot; mine: boolean; staff: boolean }) {
  const who = mine ? s.class_name : (s.teacher_name ?? "Enseignant à définir");
  return (
    <>
      <span className="slot-time">
        {hhmm(s.start_time)} – {hhmm(s.end_time)}
      </span>
      <strong className="slot-subject">{s.subject_name}</strong>
      <span className="slot-meta">
        {who}
        {s.room && (
          <>
            {" · "}
            <span className="nowrap">{/^salle/i.test(s.room) ? s.room : `Salle ${s.room}`}</span>
          </>
        )}
      </span>
      {staff && (
        <ActionForm
          action={deleteSlot}
          submitLabel={<Trash2 size={15} aria-hidden="true" />}
          submitAriaLabel={`Retirer ${s.subject_name} du ${DAYS[s.weekday - 1].toLowerCase()} ${hhmm(s.start_time)}`}
          confirmLabel="Retirer"
          className="inline-form icon-form slot-remove"
        >
          <input type="hidden" name="id" value={s.id} />
        </ActionForm>
      )}
    </>
  );
}

/** Semaine en grille horaire sur grand écran, et liste par jour sur mobile. */
export function WeekGrid({
  slots,
  days,
  mine,
  staff,
}: {
  slots: Slot[];
  days: string[];
  mine: boolean;
  staff: boolean;
}) {
  const today = new Date().getDay(); // 1 = lundi
  const first = Math.min(8 * 60, ...slots.map((s) => minutes(s.start_time)));
  const last = Math.max(17 * 60, ...slots.map((s) => minutes(s.end_time)));
  const startHour = Math.floor(first / 60);
  const endHour = Math.ceil(last / 60);
  const rows = (endHour - startHour) * 4; // pas de 15 minutes
  const row = (t: string) => Math.round((minutes(t) - startHour * 60) / 15) + 2;
  const hours = Array.from({ length: endHour - startHour }, (_, i) => startHour + i);

  return (
    <>
      <div
        className="tt-grid"
        style={{
          gridTemplateColumns: `3.5rem repeat(${days.length}, minmax(0, 1fr))`,
          gridTemplateRows: `auto repeat(${rows}, 0.95rem)`,
        }}
      >
        {days.map((day, i) => (
          <div
            key={day}
            className={i + 1 === today ? "tt-head is-today" : "tt-head"}
            style={{ gridColumn: i + 2 }}
            aria-current={i + 1 === today ? "date" : undefined}
          >
            {day}
          </div>
        ))}
        {hours.map((h, i) => (
          <div key={h} className="tt-hour" style={{ gridRow: `${i * 4 + 2} / span 4` }} aria-hidden="true">
            {String(h).padStart(2, "0")}:00
          </div>
        ))}
        {days.map((day, i) => (
          <div
            key={`bg-${day}`}
            className={i + 1 === today ? "tt-col is-today" : "tt-col"}
            style={{ gridColumn: i + 2, gridRow: `2 / span ${rows}` }}
            aria-hidden="true"
          />
        ))}
        {slots
          .filter((s) => s.weekday <= days.length)
          .map((s) => (
            <article
              key={s.id}
              className={`tt-slot ${tone(s.subject_name)}`}
              style={{ gridColumn: s.weekday + 1, gridRow: `${row(s.start_time)} / ${row(s.end_time)}` }}
              aria-label={`${DAYS[s.weekday - 1]} ${hhmm(s.start_time)} – ${hhmm(s.end_time)} : ${s.subject_name}`}
            >
              <SlotBody s={s} mine={mine} staff={staff} />
            </article>
          ))}
      </div>

      <div className="tt-list">
        {days.map((day, i) => {
          const list = slots.filter((s) => s.weekday === i + 1);
          return (
            <section key={day} className={i + 1 === today ? "tt-day is-today" : "tt-day"} aria-label={day}>
              <h3>
                {day}
                {i + 1 === today && <span className="kind-tag">Aujourd&apos;hui</span>}
              </h3>
              {list.length === 0 ? (
                <p className="muted">Pas de cours.</p>
              ) : (
                list.map((s) => (
                  <div key={s.id} className={`tt-slot ${tone(s.subject_name)}`}>
                    <SlotBody s={s} mine={mine} staff={staff} />
                  </div>
                ))
              )}
            </section>
          );
        })}
      </div>
    </>
  );
}
