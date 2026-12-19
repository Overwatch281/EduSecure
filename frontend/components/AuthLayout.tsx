import { BellRing, CalendarDays, LockKeyhole, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

/** Mise en page des écrans publics : connexion, mot de passe oublié, réinitialisation. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="login">
      <aside className="login-aside">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            <ShieldCheck size={20} strokeWidth={2.2} />
          </span>
          EduSecure
        </div>
        <div>
          <h2>La vie de l&apos;établissement, au même endroit.</h2>
          <p>
            Notes, absences, emplois du temps et documents pour la direction, les enseignants, les élèves et les
            parents.
          </p>
          <ul>
            <li>
              <CalendarDays size={18} aria-hidden="true" /> Emplois du temps et bulletins à jour
            </li>
            <li>
              <BellRing size={18} aria-hidden="true" /> Les familles prévenues à chaque note ou absence
            </li>
            <li>
              <LockKeyhole size={18} aria-hidden="true" /> Données chiffrées, accès contrôlés et journalisés
            </li>
          </ul>
        </div>
        <p className="muted" style={{ color: "#8f9bb7", margin: 0, fontSize: "0.85rem" }}>
          Plateforme sécurisée de gestion scolaire
        </p>
      </aside>
      <main className="login-main">{children}</main>
    </div>
  );
}
