import type { Metadata } from "next";
import { cookies } from "next/headers";
import type { ReactNode } from "react";

import "@fontsource-variable/inter";

import "./globals.css";

import { parseTheme, THEME_COOKIE } from "@/lib/theme";

export const metadata: Metadata = {
  title: "EduSecure",
  description: "Plateforme sécurisée de gestion scolaire",
};

export default async function RootLayout({ children }: { children: ReactNode }) {
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);
  return (
    <html lang="fr" data-theme={theme === "auto" ? undefined : theme}>
      <body>{children}</body>
    </html>
  );
}
