import {
  ChevronRight,
  DatabaseBackup,
  GraduationCap,
  Megaphone,
  Network,
  ScrollText,
  ShieldCheck,
  Upload,
  UserCog,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { apiGet, getMe, type Page } from "@/lib/api";
import { isStaff } from "@/lib/session";

type Tile = { href: string; title: string; text: string; icon: LucideIcon; tone: string; count?: string };

function Tiles({ title, tiles }: { title: string; tiles: Tile[] }) {
  return (
    <section className="admin-section" aria-labelledby={`admin-${title}`}>
      <h2 id={`admin-${title}`}>{title}</h2>
      <div className="admin-grid">
        {tiles.map(({ href, title: label, text, icon: Icon, tone, count }) => (
          <Link key={href} href={href} className="card admin-tile">
            <span className={`stat-icon tone-${tone}`} aria-hidden="true">
              <Icon size={20} />
            </span>
            <span className="admin-text">
              <strong>
                {label}
                {count && <span className="admin-count">{count}</span>}
              </strong>
              <span className="muted">{text}</span>
            </span>
            <ChevronRight size={18} aria-hidden="true" className="admin-chevron" />
          </Link>
        ))}
      </div>
    </section>
  );
}

export default async function AdministrationPage() {
  const me = await getMe();
  if (!isStaff(me.role)) notFound();
  const [users, teachers, classes, students] = await Promise.all([
    apiGet<Page<unknown>>("users/?page_size=1"),
    apiGet<Page<unknown>>("teachers/?page_size=1"),
    apiGet<Page<unknown>>("classes/?page_size=1"),
    apiGet<Page<unknown>>("students/?page_size=1"),
  ]);

  return (
    <>
      <h1>Administration</h1>
      <p className="muted page-lead">Gérez les comptes, l&apos;organisation de l&apos;établissement et la sécurité.</p>
      <Tiles
        title="Personnes"
        tiles={[
          {
            href: "/administration/comptes",
            title: "Comptes utilisateurs",
            text: "Créer, désactiver, réinitialiser un mot de passe",
            icon: UserCog,
            tone: "blue",
            count: String(users.count),
          },
          {
            href: "/administration/enseignants",
            title: "Enseignants",
            text: "Fiches et affectations aux classes",
            icon: GraduationCap,
            tone: "teal",
            count: String(teachers.count),
          },
          {
            href: "/eleves/importer",
            title: "Importer des élèves",
            text: `Depuis un fichier Excel ou CSV · ${students.count} élève${students.count > 1 ? "s" : ""} inscrit${students.count > 1 ? "s" : ""}`,
            icon: Upload,
            tone: "violet",
          },
        ]}
      />
      <Tiles
        title="Organisation"
        tiles={[
          {
            href: "/administration/structure",
            title: "Formations et classes",
            text: "Années, départements, formations, classes, matières",
            icon: Network,
            tone: "amber",
            count: `${classes.count} classe${classes.count > 1 ? "s" : ""}`,
          },
          {
            href: "/annonces",
            title: "Annonces",
            text: "Informer toute l'école, les enseignants ou une classe",
            icon: Megaphone,
            tone: "blue",
          },
        ]}
      />
      <Tiles
        title="Sécurité"
        tiles={[
          {
            href: "/journal",
            title: "Journal d'audit",
            text: "Connexions, modifications et accès refusés",
            icon: ScrollText,
            tone: "red",
          },
          ...(me.role === "ADMIN"
            ? [
                {
                  href: "/administration/sauvegardes",
                  title: "Sauvegardes",
                  text: "Sauvegardes chiffrées de la base et des documents",
                  icon: DatabaseBackup,
                  tone: "teal",
                },
              ]
            : []),
          {
            href: "/securite",
            title: "Sécurité de mon compte",
            text: "Double authentification, appareils connectés",
            icon: ShieldCheck,
            tone: "violet",
          },
        ]}
      />
    </>
  );
}
