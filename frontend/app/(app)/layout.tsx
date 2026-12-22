import Link from "next/link";
import type { ReactNode } from "react";

import { IdleLogout } from "@/components/IdleLogout";
import { ApiError, apiGet, getMe } from "@/lib/api";
import { ROLE_LABELS, isStaff } from "@/lib/session";

// Déconnexion automatique après inactivité (cahier des charges, §6).
const IDLE_MINUTES = Number(process.env.IDLE_LOGOUT_MINUTES ?? 15);

export default async function AppLayout({ children }: { children: ReactNode }) {
  const [me, unread] = await Promise.all([
    getMe(),
    apiGet<{ count: number }>("notifications/unread_count/").catch((error) => {
      // Le compteur ne doit pas bloquer la page ; les redirections passent.
      if (error instanceof ApiError) return { count: 0 };
      throw error;
    }),
  ]);
  const name = `${me.first_name} ${me.last_name}`.trim() || me.username;

  return (
    <div className="shell">
      <nav className="sidebar">
        <div className="brand">EduSecure</div>
        <Link href="/">Tableau de bord</Link>
        <Link href="/notifications">
          Notifications
          {unread.count > 0 && (
            <span className="badge" aria-label={`${unread.count} non lue(s)`}>
              {unread.count > 99 ? "99+" : unread.count}
            </span>
          )}
        </Link>
        <Link href="/annonces">Annonces</Link>
        <Link href="/eleves">Élèves</Link>
        <Link href="/classes">Classes</Link>
        <Link href="/emploi-du-temps">Emploi du temps</Link>
        <Link href="/notes">Notes</Link>
        {(isStaff(me.role) || me.role === "TEACHER") && <Link href="/evaluations">Évaluations</Link>}
        <Link href="/absences">Absences</Link>
        <Link href="/documents">Documents</Link>
        <Link href="/securite">Sécurité du compte</Link>
        {isStaff(me.role) && <Link href="/administration">Administration</Link>}
        {isStaff(me.role) && <Link href="/journal">Journal d&apos;audit</Link>}
        <div className="spacer" />
        <div className="user">
          {name}
          <br />
          {ROLE_LABELS[me.role]}
        </div>
        <form action="/api/auth/logout" method="post">
          <button className="link" type="submit">
            Se déconnecter
          </button>
        </form>
      </nav>
      <main>{children}</main>
      <IdleLogout minutes={IDLE_MINUTES} />
    </div>
  );
}
