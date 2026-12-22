import Link from "next/link";
import { notFound } from "next/navigation";

import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

export default async function AdministrationPage() {
  const me = await getMe();
  if (!isStaff(me.role)) notFound();
  const [users, teachers, programs, classes] = await Promise.all([
    apiGet<Page<unknown>>("users/?page_size=1"),
    apiGet<Page<unknown>>("teachers/?page_size=1"),
    apiGet<Page<unknown>>("programs/?page_size=1"),
    apiGet<Page<unknown>>("classes/?page_size=1"),
  ]);

  return (
    <>
      <h1>Administration</h1>
      <div className="cards">
        <Link className="card" href="/administration/comptes">
          <div className="stat">{users.count}</div>
          <div>Comptes utilisateurs</div>
          <div className="muted">Créer, désactiver, changer un mot de passe</div>
        </Link>
        <Link className="card" href="/administration/enseignants">
          <div className="stat">{teachers.count}</div>
          <div>Enseignants</div>
          <div className="muted">Fiches et affectations aux classes</div>
        </Link>
        <Link className="card" href="/administration/structure">
          <div className="stat">
            {programs.count} / {classes.count}
          </div>
          <div>Formations et classes</div>
          <div className="muted">Années, départements, formations, classes, matières</div>
        </Link>
        {me.role === "ADMIN" && (
          <Link className="card" href="/administration/sauvegardes">
            <div className="stat">🔒</div>
            <div>Sauvegardes</div>
            <div className="muted">Sauvegardes chiffrées de la base et des documents</div>
          </Link>
        )}
      </div>
    </>
  );
}
