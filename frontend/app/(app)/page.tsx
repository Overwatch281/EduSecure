import {
  Bell,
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
  const [me, d] = await Promise.all([getMe(), apiGet<Dashboard>("dashboard/")]);
  const alerts = d.security_alerts;

  return (
    <>
      <h1>Bonjour {me.first_name || me.username}</h1>
      <p className="muted">Connecté en tant que {ROLE_LABELS[me.role]}.</p>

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
      </div>

      {alerts && (
        <section className="admin-section">
          <h2>Sécurité (24 dernières heures)</h2>
          <div className="cards">
            <Stat
              value={alerts.failed_logins_24h}
              label="connexions échouées"
              href="/journal?action=LOGIN_FAILED"
              icon={KeyRound}
              tone="amber"
              alert={alerts.failed_logins_24h >= 10}
            />
            <Stat
              value={alerts.access_denied_24h}
              label="accès refusés"
              href="/journal?action=ACCESS_DENIED"
              icon={ShieldAlert}
              tone="amber"
              alert={alerts.access_denied_24h >= 10}
            />
          </div>
        </section>
      )}

      {d.today && (
        <section className="admin-section">
          <h2>Mes cours aujourd&apos;hui</h2>
          {d.today.length === 0 ? (
            <p className="muted">Aucun cours aujourd&apos;hui.</p>
          ) : (
            <ul>
              {d.today.map((s) => (
                <li key={s.id}>
                  {s.start_time}–{s.end_time} : {s.subject}, {s.class_name}
                  {s.room && ` (salle ${s.room})`}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {d.to_grade && d.to_grade.length > 0 && (
        <section className="admin-section">
          <h2>Notes à compléter</h2>
          <ul>
            {d.to_grade.map((e) => (
              <li key={e.id}>
                <Link href={`/evaluations/${e.id}`}>
                  {e.subject} — {e.title} ({e.class_name})
                </Link>{" "}
                <span className="muted">: {e.missing} élève(s) sans note</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {d.children?.map((c) => (
        <section className="admin-section" key={c.id}>
          <h2>
            {c.name}
            {c.class_name && <span className="muted"> · {c.class_name}</span>}
          </h2>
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
          <h3>Dernières notes</h3>
          {c.latest_grades.length === 0 ? (
            <p className="muted">Pas encore de note.</p>
          ) : (
            <ul>
              {c.latest_grades.map((g, i) => (
                <li key={i}>
                  {new Date(g.date).toLocaleDateString("fr-FR")} · {g.subject}, {g.title} : <strong>{g.result}</strong>
                </li>
              ))}
            </ul>
          )}
          <Link href={`/eleves/${c.id}`}>Voir le bulletin</Link>
        </section>
      ))}

      <section className="admin-section">
        <h2>Dernières annonces</h2>
        {d.announcements.length === 0 ? (
          <p className="muted">Aucune annonce.</p>
        ) : (
          d.announcements.map((a) => (
            <article key={a.id} className="announcement">
              <strong>{a.title}</strong>{" "}
              <span className="muted">
                · {new Date(a.created_at).toLocaleDateString("fr-FR")}
                {a.author_name && ` · ${a.author_name}`}
              </span>
              <p>{a.body}</p>
            </article>
          ))
        )}
        <Link href="/annonces">Toutes les annonces</Link>
      </section>
    </>
  );
}
