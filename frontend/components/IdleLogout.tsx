"use client";

import { useEffect } from "react";

const EVENTS = ["mousemove", "mousedown", "keydown", "scroll", "touchstart"] as const;
const STORAGE_KEY = "edusecure:last-activity";

/**
 * Déconnecte après une période sans activité. L'heure de dernière activité est partagée
 * entre les onglets, pour ne pas déconnecter quelqu'un qui travaille dans un autre onglet.
 */
export function IdleLogout({ minutes }: { minutes: number }) {
  useEffect(() => {
    const limit = minutes * 60 * 1000;
    let last = Date.now();
    let lastWrite = 0;
    const touch = () => {
      last = Date.now();
      if (last - lastWrite > 15_000) {
        lastWrite = last;
        try {
          localStorage.setItem(STORAGE_KEY, String(last));
        } catch {}
      }
    };
    touch();
    EVENTS.forEach((e) => window.addEventListener(e, touch, { passive: true }));
    const timer = window.setInterval(async () => {
      let shared = last;
      try {
        shared = Math.max(last, Number(localStorage.getItem(STORAGE_KEY) ?? 0));
      } catch {}
      if (Date.now() - shared < limit) return;
      window.clearInterval(timer);
      await fetch("/api/auth/logout", {
        method: "POST",
        redirect: "manual",
      }).catch(() => null);
      window.location.assign("/login?raison=inactivite");
    }, 30_000);
    return () => {
      window.clearInterval(timer);
      EVENTS.forEach((e) => window.removeEventListener(e, touch));
    };
  }, [minutes]);
  return null;
}
