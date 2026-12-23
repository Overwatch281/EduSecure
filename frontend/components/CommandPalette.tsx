"use client";

import { CornerDownLeft, Search, type LucideIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";

export type PaletteLink = { href: string; label: string; icon: LucideIcon };
type Result = { title: string; detail?: string; href: string };
type Group = { key: string; label: string; items: Result[] };

/** Événement qui ouvre la recherche depuis un autre bouton (loupe de la barre mobile). */
export const OPEN_EVENT = "edusecure:search";

const fold = (s: string) =>
  s
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

/** Palette de recherche : bouton dans le menu + raccourci Ctrl+K (⌘K sur Mac). */
export function CommandPalette({ links, onNavigate }: { links: PaletteLink[]; onNavigate?: () => void }) {
  const router = useRouter();
  const dialog = useRef<HTMLDialogElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const listId = useId();
  const [q, setQ] = useState("");
  const [groups, setGroups] = useState<Group[]>([]);
  const [loading, setLoading] = useState(false);
  const [active, setActive] = useState(0);
  const [mac, setMac] = useState(false);

  const open = useCallback(() => {
    const d = dialog.current;
    if (!d || d.open) return;
    d.showModal();
    input.current?.select();
  }, []);
  const close = useCallback(() => dialog.current?.close(), []);

  useEffect(() => {
    setMac(/Mac|iPhone|iPad/.test(navigator.platform));
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        open();
      }
    };
    window.addEventListener("keydown", onKey);
    window.addEventListener(OPEN_EVENT, open);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener(OPEN_EVENT, open);
    };
  }, [open]);

  // Recherche côté serveur, avec un petit délai pour ne pas lancer une requête à chaque touche.
  useEffect(() => {
    const term = q.trim();
    if (term.length < 2) {
      setGroups([]);
      setLoading(false);
      return;
    }
    setLoading(true);
    const ctrl = new AbortController();
    const timer = setTimeout(() => {
      fetch(`/api/search?q=${encodeURIComponent(term)}`, { signal: ctrl.signal })
        .then((r) => (r.ok ? r.json() : { groups: [] }))
        .then((data) => setGroups(Array.isArray(data.groups) ? data.groups : []))
        .catch(() => {})
        .finally(() => !ctrl.signal.aborted && setLoading(false));
    }, 200);
    return () => {
      clearTimeout(timer);
      ctrl.abort();
    };
  }, [q]);

  const pages = useMemo(() => {
    const term = fold(q.trim());
    const found = term ? links.filter((l) => fold(l.label).includes(term)) : links;
    return found.slice(0, term ? 5 : 8);
  }, [q, links]);

  const all: (Result & { icon?: LucideIcon })[] = useMemo(
    () => [...pages.map((p) => ({ title: p.label, href: p.href, icon: p.icon })), ...groups.flatMap((g) => g.items)],
    [pages, groups],
  );
  useEffect(() => setActive(0), [q, groups]);

  const go = (href: string) => {
    close();
    onNavigate?.();
    setQ("");
    router.push(href);
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!all.length) return;
      const next = (active + (e.key === "ArrowDown" ? 1 : -1) + all.length) % all.length;
      setActive(next);
      document.getElementById(`${listId}-${next}`)?.scrollIntoView({ block: "nearest" });
    } else if (e.key === "Enter" && all[active]) {
      e.preventDefault();
      go(all[active].href);
    }
  };

  let index = -1;
  const option = (item: Result & { icon?: LucideIcon }) => {
    index += 1;
    const i = index;
    const Icon = item.icon;
    return (
      <li
        key={`${item.href}-${i}`}
        id={`${listId}-${i}`}
        role="option"
        aria-selected={i === active}
        className="palette-item"
        onMouseMove={() => setActive(i)}
        onClick={() => go(item.href)}
      >
        {Icon && <Icon size={17} aria-hidden="true" />}
        <span className="palette-text">
          <span className="palette-title">{item.title}</span>
          {item.detail && <span className="palette-detail">{item.detail}</span>}
        </span>
        {i === active && <CornerDownLeft size={15} aria-hidden="true" className="palette-enter" />}
      </li>
    );
  };

  const term = q.trim();
  return (
    <>
      <button type="button" className="search-button" onClick={open}>
        <Search size={17} aria-hidden="true" />
        <span>Rechercher…</span>
        <kbd aria-label={mac ? "Commande K" : "Contrôle K"}>{mac ? "⌘K" : "Ctrl K"}</kbd>
      </button>
      <dialog
        ref={dialog}
        className="palette"
        aria-label="Recherche"
        onClick={(e) => e.target === dialog.current && close()}
      >
        <div className="palette-box">
          <div className="palette-input">
            <Search size={19} aria-hidden="true" />
            <input
              ref={input}
              type="search"
              value={q}
              onChange={(e) => setQ(e.target.value)}
              onKeyDown={onKeyDown}
              placeholder="Élève, cours, devoir, annonce, page…"
              aria-label="Rechercher"
              role="combobox"
              aria-expanded={all.length > 0}
              aria-controls={listId}
              aria-activedescendant={all.length ? `${listId}-${active}` : undefined}
              autoComplete="off"
              maxLength={80}
            />
            <kbd>Échap</kbd>
          </div>
          <div className="palette-results">
            <ul id={listId} role="listbox" aria-label="Résultats">
              {pages.length > 0 && (
                <li role="presentation">
                  <div className="palette-group" aria-hidden="true">
                    {term ? "Pages" : "Aller à"}
                  </div>
                  <ul role="group" aria-label={term ? "Pages" : "Aller à"}>
                    {pages.map((p) => option({ title: p.label, href: p.href, icon: p.icon }))}
                  </ul>
                </li>
              )}
              {groups.map((g) => (
                <li role="presentation" key={g.key}>
                  <div className="palette-group" aria-hidden="true">
                    {g.label}
                  </div>
                  <ul role="group" aria-label={g.label}>
                    {g.items.map(option)}
                  </ul>
                </li>
              ))}
            </ul>
            <p className="palette-status" role="status">
              {term.length >= 2 && loading
                ? "Recherche…"
                : term.length >= 2 && !all.length
                  ? `Aucun résultat pour « ${term} ».`
                  : term.length === 1
                    ? "Tapez au moins 2 caractères."
                    : ""}
            </p>
          </div>
        </div>
      </dialog>
    </>
  );
}
