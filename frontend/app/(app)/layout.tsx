import Link from "next/link";
import type { ReactNode } from "react";

import { getMe } from "@/lib/api";
import { ROLE_LABELS, isStaff } from "@/lib/session";

export default async function AppLayout({ children }: { children: ReactNode }) {
  const me = await getMe();
  const name = `${me.first_name} ${me.last_name}`.trim() || me.username;

  return (
    <div className="shell">
      <nav className="sidebar">
        <div className="brand">EduSecure</div>
        <Link href="/">Tableau de bord</Link>
        <Link href="/eleves">Élèves</Link>
        <Link href="/classes">Classes</Link>
        <Link href="/emploi-du-temps">Emploi du temps</Link>
        <Link href="/notes">Notes</Link>
        {(isStaff(me.role) || me.role === "TEACHER") && <Link href="/evaluations">Évaluations</Link>}
        <Link href="/absences">Absences</Link>
        <Link href="/documents">Documents</Link>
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
    </div>
  );
}
