"use client";

import { Monitor, Moon, Sun } from "lucide-react";
import { useState } from "react";

import { THEME_COOKIE, type Theme } from "@/lib/theme";

const OPTIONS: { value: Theme; label: string; icon: typeof Sun }[] = [
  { value: "auto", label: "Automatique (selon l'appareil)", icon: Monitor },
  { value: "light", label: "Clair", icon: Sun },
  { value: "dark", label: "Sombre", icon: Moon },
];

/** Choix du thème : appliqué tout de suite et gardé un an dans un cookie (lu par le serveur, sans clignotement). */
export function ThemeToggle({ initial, withLabels = false }: { initial: Theme; withLabels?: boolean }) {
  const [theme, setTheme] = useState<Theme>(initial);

  function choose(value: Theme) {
    setTheme(value);
    const root = document.documentElement;
    if (value === "auto") root.removeAttribute("data-theme");
    else root.setAttribute("data-theme", value);
    const secure = location.protocol === "https:" ? "; Secure" : "";
    document.cookie = `${THEME_COOKIE}=${value}; Path=/; Max-Age=31536000; SameSite=Lax${secure}`;
  }

  return (
    <div className={withLabels ? "theme-toggle with-labels" : "theme-toggle"} role="group" aria-label="Thème">
      {OPTIONS.map(({ value, label, icon: Icon }) => (
        <button
          key={value}
          type="button"
          aria-pressed={theme === value}
          title={label}
          aria-label={withLabels ? undefined : label}
          onClick={() => choose(value)}
        >
          <Icon size={16} aria-hidden="true" />
          {withLabels && <span>{value === "auto" ? "Automatique" : label}</span>}
        </button>
      ))}
    </div>
  );
}
