import type { ReactNode } from "react";

import { AppShell } from "@/components/AppShell";
import { IdleLogout } from "@/components/IdleLogout";
import { ApiError, apiGet, getMe } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/session";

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
    <AppShell role={me.role} name={name} roleLabel={ROLE_LABELS[me.role]} unread={unread.count}>
      {children}
      <IdleLogout minutes={IDLE_MINUTES} />
    </AppShell>
  );
}
