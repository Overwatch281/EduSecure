"use client";

import {
  Award,
  Bell,
  BookOpenCheck,
  CalendarClock,
  CalendarDays,
  ClipboardList,
  FileText,
  GraduationCap,
  LayoutDashboard,
  Library,
  LogOut,
  Mail,
  Megaphone,
  Menu,
  ScrollText,
  Search,
  Settings,
  ShieldCheck,
  UserRound,
  UserX,
  Wallet,
  Users,
  X,
  type LucideIcon,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import type { Role } from "@/lib/session";
import type { Theme } from "@/lib/theme";

import { CommandPalette, OPEN_EVENT } from "./CommandPalette";
import { ThemeToggle } from "./ThemeToggle";

type Item = { href: string; label: string; icon: LucideIcon; badge?: number };

function sections(role: Role, unread: number, unreadMessages: number): { title?: string; items: Item[] }[] {
  const staff = role === "ADMIN" || role === "DIRECTION";
  const family = role === "PARENT" || role === "STUDENT";
  const schooling: Item[] = [
    { href: "/cours", label: family ? "Mes cours" : "Cours en ligne", icon: Library },
    {
      href: "/eleves",
      label: role === "PARENT" ? "Mes enfants" : role === "STUDENT" ? "Mon dossier" : "Élèves",
      icon: GraduationCap,
    },
    { href: "/classes", label: "Classes", icon: Users },
    { href: "/emploi-du-temps", label: "Emploi du temps", icon: CalendarDays },
    { href: "/calendrier", label: "Calendrier", icon: CalendarClock },
    { href: "/notes", label: "Notes", icon: BookOpenCheck },
    ...(!family ? [{ href: "/evaluations", label: "Évaluations", icon: ClipboardList }] : []),
    { href: "/absences", label: "Absences", icon: UserX },
    { href: "/documents", label: "Documents", icon: FileText },
    ...(family || staff ? [{ href: "/paiements", label: "Paiements", icon: Wallet }] : []),
    ...(family ? [{ href: "/mes-badges", label: role === "PARENT" ? "Badges" : "Mes badges", icon: Award }] : []),
  ];
  return [
    {
      items: [
        { href: "/", label: "Tableau de bord", icon: LayoutDashboard },
        {
          href: "/notifications",
          label: "Notifications",
          icon: Bell,
          badge: unread,
        },
        { href: "/messages", label: "Messages", icon: Mail, badge: unreadMessages },
        { href: "/annonces", label: "Annonces", icon: Megaphone },
      ],
    },
    { title: "Scolarité", items: schooling },
    ...(staff
      ? [
          {
            title: "Gestion",
            items: [
              {
                href: "/administration",
                label: "Administration",
                icon: Settings,
              },
              { href: "/journal", label: "Journal d'audit", icon: ScrollText },
            ],
          },
        ]
      : []),
    {
      title: "Compte",
      items: [
        { href: "/profil", label: "Mon profil", icon: UserRound },
        { href: "/securite", label: "Sécurité du compte", icon: ShieldCheck },
      ],
    },
  ];
}

function isActive(pathname: string, href: string) {
  return href === "/" ? pathname === "/" : pathname === href || pathname.startsWith(`${href}/`);
}

export function Brand() {
  return (
    <>
      <span className="brand-mark" aria-hidden="true">
        <ShieldCheck size={20} strokeWidth={2.2} />
      </span>
      EduSecure
    </>
  );
}

export function AppShell({
  role,
  name,
  roleLabel,
  unread,
  unreadMessages = 0,
  avatarVersion = "",
  theme = "auto",
  children,
}: {
  role: Role;
  name: string;
  roleLabel: string;
  unread: number;
  unreadMessages?: number;
  avatarVersion?: string;
  theme?: Theme;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const [open, setOpen] = useState(false);
  const menu = sections(role, unread, unreadMessages);
  const links = menu.flatMap((section) => section.items.map(({ href, label, icon }) => ({ href, label, icon })));
  const initials = name
    .split(/\s+/)
    .map((part) => part[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  // Fermer le menu mobile après un changement de page, ou avec Échap.
  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <div className={open ? "shell nav-open" : "shell"}>
      <a className="skip-link" href="#contenu">
        Aller au contenu
      </a>
      <header className="topbar">
        <Link href="/" className="brand">
          <Brand />
        </Link>
        <div className="topbar-actions">
          <button
            type="button"
            className="menu-button"
            aria-label="Rechercher"
            onClick={() => window.dispatchEvent(new Event(OPEN_EVENT))}
          >
            <Search size={21} aria-hidden="true" />
          </button>
          <button
            type="button"
            className="menu-button"
            aria-expanded={open}
            aria-controls="menu-principal"
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <X size={22} aria-hidden="true" /> : <Menu size={22} aria-hidden="true" />}
            <span className="sr-only">{open ? "Fermer le menu" : "Ouvrir le menu"}</span>
            {!open && unread + unreadMessages > 0 && (
              <span className="badge">{unread + unreadMessages > 99 ? "99+" : unread + unreadMessages}</span>
            )}
          </button>
        </div>
      </header>
      {open && (
        <button type="button" className="nav-backdrop" aria-label="Fermer le menu" onClick={() => setOpen(false)} />
      )}

      <nav className="sidebar" id="menu-principal" aria-label="Menu principal">
        <Link href="/" className="brand">
          <Brand />
        </Link>
        <CommandPalette links={links} onNavigate={() => setOpen(false)} />
        {menu.map((section, i) => (
          <div key={section.title ?? i} role="group" aria-label={section.title}>
            {section.title && <div className="nav-section">{section.title}</div>}
            {section.items.map(({ href, label, icon: Icon, badge }) => (
              <Link
                key={href}
                href={href}
                className="nav-link"
                onClick={() => setOpen(false)}
                aria-current={isActive(pathname, href) ? "page" : undefined}
              >
                <Icon size={19} aria-hidden="true" />
                {label}
                {!!badge && (
                  <span className="badge">
                    {badge > 99 ? "99+" : badge}
                    <span className="sr-only"> non lue(s)</span>
                  </span>
                )}
              </Link>
            ))}
          </div>
        ))}
        <div className="spacer" />
        <ThemeToggle initial={theme} />
        <Link href="/profil" className="user-card" onClick={() => setOpen(false)}>
          {avatarVersion ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              className="avatar"
              src={`/api/avatar?v=${encodeURIComponent(avatarVersion)}`}
              alt=""
              width={36}
              height={36}
            />
          ) : (
            <span className="avatar" aria-hidden="true">
              {initials}
            </span>
          )}
          <div className="user">
            <strong>{name}</strong>
            {roleLabel}
            <span className="sr-only"> : mon profil</span>
          </div>
        </Link>
        <form action="/api/auth/logout" method="post">
          <button className="link" type="submit">
            <LogOut size={19} aria-hidden="true" />
            Se déconnecter
          </button>
        </form>
      </nav>

      <main id="contenu" tabIndex={-1}>
        {children}
      </main>
    </div>
  );
}
