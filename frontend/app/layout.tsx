import type { Metadata } from "next";
import type { ReactNode } from "react";

import "@fontsource-variable/inter";

import "./globals.css";

export const metadata: Metadata = {
  title: "EduSecure",
  description: "Plateforme sécurisée de gestion scolaire",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="fr">
      <body>{children}</body>
    </html>
  );
}
