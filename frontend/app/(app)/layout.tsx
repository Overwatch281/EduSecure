import { cookies } from "next/headers";
import type { ReactNode } from "react";

import { AppShell } from "@/components/AppShell";
import { Assistant } from "@/components/Assistant";
import { IdleLogout } from "@/components/IdleLogout";
import { ApiError, apiGet, getMe } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/session";
import { parseTheme, THEME_COOKIE } from "@/lib/theme";

// Déconnexion automatique après inactivité (cahier des charges, §6).
const IDLE_MINUTES = Number(process.env.IDLE_LOGOUT_MINUTES ?? 15);

export default async function AppLayout({ children }: { children: ReactNode }) {
  // Les compteurs ne doivent pas bloquer la page ; les redirections passent.
  const counter = (path: string) =>
    apiGet<{ count: number }>(path).catch((error) => {
      if (error instanceof ApiError) return { count: 0 };
      throw error;
    });
  const [me, unread, unreadMessages, assistant] = await Promise.all([
    getMe(),
    counter("notifications/unread_count/"),
    counter("conversations/unread_count/"),
    apiGet<{ enabled: boolean }>("assistant/").catch(() => ({ enabled: false })),
  ]);
  const name = `${me.first_name} ${me.last_name}`.trim() || me.username;
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);

  return (
    <AppShell
      role={me.role}
      name={name}
      roleLabel={ROLE_LABELS[me.role]}
      unread={unread.count}
      unreadMessages={unreadMessages.count}
      avatarVersion={me.has_avatar ? me.avatar_version || "1" : ""}
      theme={theme}
    >
      {children}
      <IdleLogout minutes={IDLE_MINUTES} />
      {assistant.enabled && (
        <Assistant role={me.role} firstName={me.first_name || me.username} username={me.username} />
      )}
    </AppShell>
  );
}
