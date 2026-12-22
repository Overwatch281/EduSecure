"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState, type FormEvent } from "react";

export function LoginForm({ notice }: { notice?: string }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);
  const [otpStep, setOtpStep] = useState(false);
  const otpRef = useRef<HTMLInputElement>(null);

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(null);
    const form = new FormData(event.currentTarget);
    const response = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: form.get("username"),
        password: form.get("password"),
        otp: form.get("otp") ?? "",
      }),
    }).catch(() => null);
    setPending(false);
    if (response?.ok) {
      router.replace("/");
      router.refresh();
      return;
    }
    const body = (await response?.json().catch(() => null)) as { detail?: string; otp_required?: boolean } | null;
    if (body?.otp_required && !otpStep) {
      // Mot de passe correct : on demande le code à 6 chiffres.
      setOtpStep(true);
      setTimeout(() => otpRef.current?.focus(), 0);
      return;
    }
    setError(body?.detail ?? "Connexion impossible.");
  }

  return (
    <form className="card" onSubmit={onSubmit}>
      <div className="brand">EduSecure</div>
      <div>
        <h2>{otpStep ? "Vérification en deux étapes" : "Connexion"}</h2>
        <p className="muted" style={{ margin: "0.25rem 0 0" }}>
          {otpStep ? "Ouvrez votre application d'authentification." : "Accédez à votre espace EduSecure."}
        </p>
      </div>
      {notice && <p className="success">{notice}</p>}
      <label style={otpStep ? { display: "none" } : undefined}>
        Identifiant, e-mail ou matricule
        <input id="login-username" name="username" autoComplete="username" required />
      </label>
      <label htmlFor="login-password" style={otpStep ? { display: "none" } : undefined}>
        Mot de passe
        <input id="login-password" name="password" type="password" autoComplete="current-password" required />
      </label>
      {otpStep && (
        <label>
          Code de vérification (application d&apos;authentification)
          <input
            ref={otpRef}
            name="otp"
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="[0-9 ]{6,7}"
            maxLength={7}
            required
            placeholder="123456"
          />
        </label>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" disabled={pending}>
        {pending ? "Connexion…" : otpStep ? "Valider le code" : "Se connecter"}
      </button>
      {otpStep ? (
        <button
          type="button"
          className="link"
          onClick={() => {
            setOtpStep(false);
            setError(null);
          }}
        >
          Revenir à l&apos;identifiant
        </button>
      ) : (
        <Link href="/mot-de-passe-oublie">Mot de passe oublié ?</Link>
      )}
    </form>
  );
}
