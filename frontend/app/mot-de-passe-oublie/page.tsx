"use client";

import Link from "next/link";

import { AuthLayout } from "@/components/AuthLayout";
import { useState, type FormEvent } from "react";

export default function ForgotPasswordPage() {
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    const email = new FormData(event.currentTarget).get("email");
    const response = await fetch("/api/auth/password-reset", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ email }),
    }).catch(() => null);
    setPending(false);
    const body = (await response?.json().catch(() => null)) as { detail?: string } | null;
    setMessage({ ok: !!response?.ok, text: body?.detail ?? "Le serveur est injoignable." });
  }

  return (
    <AuthLayout>
      <form className="card" onSubmit={onSubmit}>
        <div className="brand">EduSecure</div>
        <h2 style={{ margin: 0 }}>Mot de passe oublié</h2>
        <p className="muted">
          Saisissez l&apos;adresse e-mail de votre compte. Si vous n&apos;en avez pas, demandez un nouveau mot de passe à
          l&apos;administration de l&apos;établissement.
        </p>
        <label>
          Adresse e-mail
          <input name="email" type="email" autoComplete="email" required />
        </label>
        {message && (
          <p className={message.ok ? "success" : "error"} role="alert">
            {message.text}
          </p>
        )}
        <button type="submit" disabled={pending}>
          {pending ? "Envoi…" : "Recevoir un lien"}
        </button>
        <Link href="/login">Retour à la connexion</Link>
      </form>
    </AuthLayout>
  );
}
