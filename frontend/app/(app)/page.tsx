import {
  BarChart3,
  Bell,
  CalendarDays,
  Clock,
  Library,
  Mail,
  Megaphone,
  BookOpenCheck,
  CalendarClock,
  ClipboardList,
  FileText,
  GraduationCap,
  KeyRound,
  ShieldAlert,
  TrendingUp,
  UserCheck,
  UserX,
  Users,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";

import { apiGet, getMe } from "@/lib/api";
import { gradeTone } from "@/lib/courses";
import { ROLE_LABELS } from "@/lib/session";

type Slot = {
  id: number;
  weekday_label: string;
  start_time: string;
  end_time: string;
  subject: string;
  class_name: string;
  room: string;
};
type Announcement = {
  id: number;
  title: string;
  body: string;
  author_name: string | null;
  created_at: string;
};
type Dashboard = {
  role: string;
  unread_notifications: number;
  announcements: Announcement[];
  // Direction
  students_total?: number;
  enrollments_pending?: number;
  enrollments_recent?: number;
  absences_unjustified_30d?: number;
  overall_average?: number | null;
  subject_averages?: { subject: string; average: number; count: number }[];
  security_alerts?: { failed_logins_24h: number; access_denied_24h: number };
  // Enseignant
  today?: Slot[];
  classes_count?: number;
  evaluations_count?: number;
  to_grade?: {
    id: number;
    title: string;
    subject: string;
    class_name: string;
    missing: number;
  }[];
  absences_today?: number;
  // Famille
  children?: {
    id: number;
    name: string;
    class_name: string | null;
    next_slot: Slot | null;
    latest_grades: {
      subject: string;
      title: string;
      result: string;
      date: string;
    }[];
    absences_unjustified: number;
    documents: number;
  }[];
};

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

const KIND_LABELS: Record<CalendarEvent["kind"], string> = {
  devoir: "Devoir",
  quiz: "Quiz",
  evaluation: "Évaluation",
  visio: "Visio",
};

function iso(d: Date) {
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

/** « 12,5/20 » → ton de couleur ; « absent » ou « non noté » → neutre. */
function resultTone(result: string) {
  const m = result.replace(",", ".").match(/^([\d.]+)\/([\d.]+)$/);
  return m ? gradeTone(m[1], m[2]) : "grade-none";
}

function Upcoming({ events }: { events: CalendarEvent[] }) {
  if (events.length === 0) return <p className="muted">Rien de prévu dans les deux prochaines semaines.</p>;
  return (
    <ul className="upcoming">
      {events.map((e, i) => {
        const d = new Date(e.at);
        return (
          <li key={i}>
            <Link href={e.link}>
              <span className="date-tile" aria-hidden="true">
                <small>{d.toLocaleDateString("fr-FR", { month: "short" }).replace(".", "")}</small>
                <span>{d.getDate()}</span>
              </span>
              <span style={{ minWidth: 0 }}>
                <span className="ev-title">{e.title}</span>
                <span className="ev-meta">
                  <span className="sr-only">
                    {d.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long" })} ·{" "}
                  </span>
                  {e.course}
                  {!e.all_day && ` · ${d.toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" })}`}
                  {e.who && ` · ${e.who}`}
                </span>
              </span>
              <span className={`kind-tag ev-${e.kind}`}>{e.done ? "Fait" : KIND_LABELS[e.kind]}</span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

function Averages({ rows }: { rows: { subject: string; average: number; count: number }[] }) {
  if (rows.length === 0) return <p className="muted">Pas encore de note.</p>;
  return (
    <>
      <ul className="bars">
        {rows.map((r) => (
          <li key={r.subject} className={gradeTone(r.average)}>
            <span className="bar-label" title={r.subject}>
              {r.subject}
            </span>
            <span className="bar-track" aria-hidden="true">
              <span className="bar-fill" style={{ width: `${Math.min(100, (r.average / 20) * 100)}%` }} />
            </span>
            <span className="bar-value">
              {r.average.toLocaleString("fr-FR", { maximumFractionDigits: 1 })}
              <span className="sr-only"> sur 20, {r.count} note(s)</span>
            </span>
          </li>
        ))}
      </ul>
      <p className="bars-legend">Moyenne sur 20 par matière · le trait marque 10/20.</p>
    </>
  );
}

type Tone = "blue" | "teal" | "amber" | "red" | "violet";

// « absence(s) » devient « absence » ou « absences » selon le nombre affiché.
function plural(label: string, value: number | string) {
  return label.replaceAll("(s)", typeof value === "number" && value <= 1 ? "" : "s");
}

function Stat({
  value,
  label,
  href,
  alert,
  icon: Icon,
  tone = "blue",
}: {
  value: number | string;
  label: string;
  href?: string;
  alert?: boolean;
  icon: LucideIcon;
  tone?: Tone;
}) {
  const body = (
    <>
      <span className={`stat-icon tone-${alert ? "red" : tone}`} aria-hidden="true">
        <Icon size={20} />
      </span>
      <div>
        <div className={alert ? "stat stat-alert" : "stat"}>{value}</div>
        <div className="muted stat-label">{plural(label, value)}</div>
      </div>
    </>
  );
  return href ? (
    <Link className="card stat-card" href={href}>
      {body}
    </Link>
  ) : (
    <div className="card stat-card">{body}</div>
  );
}

export default async function DashboardPage() {
  const today = new Date();
  const until = new Date(today.getTime() + 14 * 86400000);
  const [me, d, calendar] = await Promise.all([
    getMe(),
    apiGet<Dashboard>("dashboard/"),
    apiGet<{ events: CalendarEvent[] }>(`calendar/?start=${iso(today)}&end=${iso(until)}`).catch(() => ({
      events: [] as CalendarEvent[],
    })),
  ]);
  const alerts = d.security_alerts;
  const now = Date.now();
  const upcoming = calendar.events
    // Les éléments masqués aux élèves restent dans le calendrier, pas dans « À venir ».
    .filter((e) => !e.hidden && new Date(e.at).getTime() >= now - (e.all_day ? 86400000 : 0))
    .sort((a, b) => a.at.localeCompare(b.at))
    .slice(0, 6);
  const family = me.role === "STUDENT" || me.role === "PARENT";
  const hhmm = `${String(today.getHours()).padStart(2, "0")}:${String(today.getMinutes()).padStart(2, "0")}`;

  return (
    <>
      <section className="hero" aria-labelledby="hello">
        <div>
          <span className="hero-date">
            {today.toLocaleDateString("fr-FR", { weekday: "long", day: "numeric", month: "long", year: "numeric" })}
          </span>
          <h1 id="hello">
            Bonjour {me.first_name || me.username}
            <span className="role-chip">{ROLE_LABELS[me.role]}</span>
          </h1>
          <p>
            {d.unread_notifications > 0
              ? `Vous avez ${d.unread_notifications} notification${d.unread_notifications > 1 ? "s" : ""} non lue${d.unread_notifications > 1 ? "s" : ""}.`
              : "Tout est à jour."}
          </p>
        </div>
        <nav className="hero-actions" aria-label="Accès rapides">
          <Link href="/cours">
            <Library size={16} aria-hidden="true" /> {family ? "Mes cours" : "Cours en ligne"}
          </Link>
          <Link href="/calendrier">
            <CalendarDays size={16} aria-hidden="true" /> Calendrier
          </Link>
          <Link href="/messages">
            <Mail size={16} aria-hidden="true" /> Messages
          </Link>
        </nav>
      </section>

      <div className="cards">
        <Stat
          value={d.unread_notifications}
          label="notification(s) non lue(s)"
          href="/notifications"
          icon={Bell}
          tone="violet"
        />

        {d.students_total !== undefined && (
          <>
            <Stat value={d.students_total} label="élèves actifs" href="/eleves" icon={GraduationCap} />
            <Stat
              value={d.enrollments_pending ?? 0}
              label="inscriptions en attente"
              href="/administration"
              icon={UserCheck}
              tone="amber"
            />
            <Stat
              value={d.absences_unjustified_30d ?? 0}
              label="absences non justifiées sur 30 jours"
              href="/absences"
              icon={UserX}
              tone="red"
            />
            <Stat
              value={d.overall_average != null ? d.overall_average.toLocaleString("fr-FR") : "—"}
              label="moyenne générale /20"
              icon={TrendingUp}
              tone="teal"
            />
          </>
        )}

        {d.classes_count !== undefined && (
          <>
            <Stat value={d.classes_count} label="classe(s)" href="/classes" icon={Users} />
            <Stat
              value={d.evaluations_count ?? 0}
              label="évaluation(s)"
              href="/evaluations"
              icon={ClipboardList}
              tone="teal"
            />
            <Stat
              value={d.absences_today ?? 0}
              label="absence(s) ou retard(s) saisi(s) aujourd'hui"
              href="/absences"
              icon={UserX}
              tone="amber"
            />
          </>
        )}

        {alerts && (
          <>
            <Stat
              value={alerts.failed_logins_24h}
              label="connexions échouées (24 h)"
              href="/journal?action=LOGIN_FAILED"
              icon={KeyRound}
              tone="amber"
              alert={alerts.failed_logins_24h >= 10}
            />
            <Stat
              value={alerts.access_denied_24h}
              label="accès refusés (24 h)"
              href="/journal?action=ACCESS_DENIED"
              icon={ShieldAlert}
              tone="amber"
              alert={alerts.access_denied_24h >= 10}
            />
          </>
        )}
      </div>

      <div className="dash-grid">
        <section className="card" aria-labelledby="upcoming-title">
          <h2 id="upcoming-title">
            <CalendarClock size={18} aria-hidden="true" /> À venir
          </h2>
          <Upcoming events={upcoming} />
          <Link className="panel-link" href="/calendrier">
            Ouvrir le calendrier
          </Link>
        </section>

        {d.today && (
          <section className="card" aria-labelledby="today-title">
            <h2 id="today-title">
              <Clock size={18} aria-hidden="true" /> Mes cours aujourd&apos;hui
            </h2>
            {d.today.length === 0 ? (
              <p className="muted">Aucun cours aujourd&apos;hui.</p>
            ) : (
              <ul className="timeline">
                {d.today.map((s) => (
                  <li key={s.id} className={s.start_time <= hhmm && hhmm < s.end_time ? "now" : undefined}>
                    <span className="time">
                      {s.start_time}–{s.end_time}
                    </span>
                    <span>
                      <strong>{s.subject}</strong> · {s.class_name}
                      {s.room && (
                        <span className="muted"> · {/^salle/i.test(s.room) ? s.room : `salle ${s.room}`}</span>
                      )}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {d.subject_averages && (
          <section className="card" aria-labelledby="avg-title">
            <h2 id="avg-title">
              <BarChart3 size={18} aria-hidden="true" /> Moyennes par matière
            </h2>
            <Averages rows={d.subject_averages} />
          </section>
        )}

        {d.to_grade && d.to_grade.length > 0 && (
          <section className="card" aria-labelledby="grade-title">
            <h2 id="grade-title">
              <ClipboardList size={18} aria-hidden="true" /> Notes à compléter
            </h2>
            <ul className="upcoming">
              {d.to_grade.slice(0, 5).map((e) => (
                <li key={e.id}>
                  <Link href={`/evaluations/${e.id}`}>
                    <span className="date-tile" aria-hidden="true">
                      <span>{e.missing}</span>
                    </span>
                    <span style={{ minWidth: 0 }}>
                      <span className="ev-title">{e.title}</span>
                      <span className="ev-meta">
                        {e.subject} · {e.class_name} · {e.missing} élève{e.missing > 1 ? "s" : ""} sans note
                      </span>
                    </span>
                    <span aria-hidden="true" />
                  </Link>
                </li>
              ))}
            </ul>
            <Link className="panel-link" href="/evaluations">
              Toutes les évaluations
            </Link>
          </section>
        )}
      </div>

      {d.children?.map((c) => (
        <section key={c.id} aria-labelledby={`child-${c.id}`}>
          <div className="section-head">
            <h2 id={`child-${c.id}`}>
              {c.name}
              {c.class_name && <span className="muted"> · {c.class_name}</span>}
            </h2>
            <Link href={`/eleves/${c.id}`}>Voir le bulletin</Link>
          </div>
          <div className="cards">
            <div className="card stat-card">
              <span className="stat-icon tone-blue" aria-hidden="true">
                <CalendarClock size={20} />
              </span>
              <div>
                <div className="muted">Prochain cours</div>
                {c.next_slot ? (
                  <strong>
                    {c.next_slot.weekday_label} {c.next_slot.start_time} : {c.next_slot.subject}
                  </strong>
                ) : (
                  <span>—</span>
                )}
              </div>
            </div>
            <Stat
              value={c.absences_unjustified}
              label="absence(s) à justifier"
              href="/absences"
              icon={UserX}
              tone="amber"
              alert={c.absences_unjustified > 0}
            />
            <Stat
              value={c.documents}
              label="document(s)"
              href={`/documents?eleve=${c.id}`}
              icon={FileText}
              tone="teal"
            />
          </div>
          <div className="card" style={{ marginTop: "1rem" }}>
            <h3 style={{ marginTop: 0 }}>Dernières notes</h3>
            {c.latest_grades.length === 0 ? (
              <p className="muted">Pas encore de note.</p>
            ) : (
              <ul className="upcoming">
                {c.latest_grades.map((g, i) => (
                  <li key={i}>
                    <Link href={`/eleves/${c.id}`}>
                      <span className="date-tile" aria-hidden="true">
                        <small>
                          {new Date(g.date).toLocaleDateString("fr-FR", { month: "short" }).replace(".", "")}
                        </small>
                        <span>{new Date(g.date).getDate()}</span>
                      </span>
                      <span style={{ minWidth: 0 }}>
                        <span className="ev-title">{g.title}</span>
                        <span className="ev-meta">{g.subject}</span>
                      </span>
                      <span className={`grade-chip ${resultTone(g.result)}`}>{g.result}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>
      ))}

      <div className="section-head">
        <h2>
          <Megaphone size={18} aria-hidden="true" className="inline-icon" /> Dernières annonces
        </h2>
        <Link href="/annonces">Toutes les annonces</Link>
      </div>
      {d.announcements.length === 0 ? (
        <p className="muted">Aucune annonce.</p>
      ) : (
        <div className="announce-grid">
          {d.announcements.map((a) => (
            <article key={a.id} className="card announce-card">
              <h3>{a.title}</h3>
              <span className="muted">
                {new Date(a.created_at).toLocaleDateString("fr-FR")}
                {a.author_name && ` · ${a.author_name}`}
              </span>
              <p>{a.body}</p>
            </article>
          ))}
        </div>
      )}
    </>
  );
}
