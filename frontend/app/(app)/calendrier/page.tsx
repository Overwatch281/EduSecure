import { ChevronLeft, ChevronRight } from "lucide-react";
import Link from "next/link";

import { apiGet } from "@/lib/api";

type CalendarEvent = {
  kind: "devoir" | "quiz" | "evaluation" | "visio";
  title: string;
  at: string;
  all_day: boolean;
  label: string;
  course: string;
  class_name: string;
  link: string;
  done: boolean | null;
  missed: boolean;
  hidden?: boolean;
  who: string;
};

const MONTHS = [
  "janvier",
  "février",
  "mars",
  "avril",
  "mai",
  "juin",
  "juillet",
  "août",
  "septembre",
  "octobre",
  "novembre",
  "décembre",
];
const WEEKDAYS = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."];

function iso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function monthParam(year: number, month: number) {
  const d = new Date(year, month, 1);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
}

export default async function CalendarPage({ searchParams }: { searchParams: Promise<{ mois?: string }> }) {
  const { mois } = await searchParams;
  const now = new Date();
  const match = /^(\d{4})-(\d{2})$/.exec(mois ?? "");
  const year = match ? Number(match[1]) : now.getFullYear();
  const month = match && Number(match[2]) >= 1 && Number(match[2]) <= 12 ? Number(match[2]) - 1 : now.getMonth();

  const first = new Date(year, month, 1);
  const gridStart = new Date(year, month, 1 - ((first.getDay() + 6) % 7));
  const days = Array.from(
    { length: 42 },
    (_, i) => new Date(gridStart.getFullYear(), gridStart.getMonth(), gridStart.getDate() + i),
  );
  const data = await apiGet<{ events: CalendarEvent[] }>(`calendar/?start=${iso(days[0])}&end=${iso(days[41])}`);
  const byDay = new Map<string, CalendarEvent[]>();
  for (const ev of data.events) {
    const key = iso(new Date(ev.at));
    byDay.set(key, [...(byDay.get(key) ?? []), ev]);
  }
  const today = iso(now);
  const monthEvents = data.events.filter((ev) => new Date(ev.at).getMonth() === month);
  const pending = monthEvents.filter((ev) => ev.done === false && !ev.missed && new Date(ev.at) >= now).length;

  return (
    <>
      <div className="course-header">
        <div>
          <h1>Calendrier</h1>
          <p className="muted">
            Devoirs à rendre, quiz et évaluations de vos cours.
            {pending > 0 &&
              ` ${pending} échéance${pending > 1 ? "s" : ""} à venir non faite${pending > 1 ? "s" : ""} ce mois-ci.`}
          </p>
        </div>
        <nav className="month-nav" aria-label="Changer de mois">
          <Link
            className="button secondary"
            href={`/calendrier?mois=${monthParam(year, month - 1)}`}
            aria-label="Mois précédent"
          >
            <ChevronLeft size={18} aria-hidden="true" />
          </Link>
          <h2 aria-live="polite">
            {MONTHS[month]} {year}
          </h2>
          <Link
            className="button secondary"
            href={`/calendrier?mois=${monthParam(year, month + 1)}`}
            aria-label="Mois suivant"
          >
            <ChevronRight size={18} aria-hidden="true" />
          </Link>
          <Link className="button secondary" href="/calendrier">
            Aujourd'hui
          </Link>
        </nav>
      </div>
      <ul className="legend" aria-label="Légende">
        <li className="ev-devoir">Devoir</li>
        <li className="ev-quiz">Quiz</li>
        <li className="ev-evaluation">Évaluation</li>
        <li className="ev-visio">Classe virtuelle</li>
      </ul>
      <div className="month" role="list">
        {WEEKDAYS.map((d) => (
          <div key={d} className="month-weekday" aria-hidden="true">
            {d}
          </div>
        ))}
        {days.map((d) => {
          const key = iso(d);
          const events = byDay.get(key) ?? [];
          const outside = d.getMonth() !== month;
          const classes = ["month-day", outside && "outside", key === today && "today", !events.length && "no-events"]
            .filter(Boolean)
            .join(" ");
          return (
            <div key={key} role="listitem" className={classes} aria-current={key === today ? "date" : undefined}>
              <span className="month-date">
                <span className="sr-only">
                  {d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })}
                </span>
                <span aria-hidden="true">
                  <span className="month-weekday-inline">{WEEKDAYS[(d.getDay() + 6) % 7]} </span>
                  {d.getDate()}
                </span>
              </span>
              {events.length > 0 && (
                <ul className="month-events">
                  {events.map((ev, i) => (
                    <li
                      key={i}
                      className={`ev-${ev.kind}${ev.done ? " done" : ""}${ev.missed ? " missed" : ""}${ev.hidden ? " is-hidden" : ""}`}
                    >
                      <Link href={ev.link}>
                        <span className="ev-time">
                          {ev.all_day
                            ? ev.label
                            : `${ev.label} · ${new Date(ev.at).toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`}
                        </span>
                        <span className="ev-title">{ev.title}</span>
                        <span className="ev-course">
                          {ev.course} · {ev.class_name}
                          {ev.who && ` · ${ev.who}`}
                          {ev.done === true && " · fait"}
                          {ev.done === false && (ev.missed ? " · non rendu" : " · à faire")}
                        </span>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </div>
      {monthEvents.length === 0 && <p className="empty">Aucune échéance ce mois-ci.</p>}
    </>
  );
}
