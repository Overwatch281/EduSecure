"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";

export function ResetForm({ uid, token }: { uid: string; token: string }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (form.get("new_password") !== form.get("confirm")) {
      setError("Les deux mots de passe ne correspondent pas.");
      return;
    }
    setPending(true);
    setError(null);
    const response = await fetch("/api/auth/password-reset/confirm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ uid, token, new_password: form.get("new_password") }),
    }).catch(() => null);
    setPending(false);
    if (response?.ok) {
      router.replace("/login?raison=reinitialise");
      return;
    }
    const body = (await response?.json().catch(() => null)) as { detail?: string } | null;
    setError(body?.detail ?? "Le serveur est injoignable.");
  }

  return (
    <form className="card" onSubmit={onSubmit}>
      <div className="brand">EduSecure</div>
      <h2 style={{ margin: 0 }}>Nouveau mot de passe</h2>
      <p className="muted">Au moins 12 caractères, pas un mot de passe courant.</p>
      <label>
        Nouveau mot de passe
        <input name="new_password" type="password" autoComplete="new-password" minLength={12} required />
      </label>
      <label>
        Confirmation
        <input name="confirm" type="password" autoComplete="new-password" minLength={12} required />
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" disabled={pending}>
        {pending ? "Enregistrement…" : "Enregistrer"}
      </button>
      <Link href="/mot-de-passe-oublie">Demander un nouveau lien</Link>
    </form>
  );
}
