"use client";

import { startTransition, useActionState } from "react";

import { ActionForm } from "@/components/ActionForm";

import { enableTwoFactor, startTwoFactor, type SetupState } from "./actions";

export function TwoFactorSetup() {
  const [setup, run, pending] = useActionState<SetupState>(startTwoFactor, {});

  if (!setup.qr) {
    return (
      <div className="form-actions">
        <button type="button" disabled={pending} onClick={() => startTransition(run)}>
          {pending ? "Préparation…" : "Activer la double authentification"}
        </button>
        {setup.error && <span className="error">{setup.error}</span>}
      </div>
    );
  }
  return (
    <div className="two-factor">
      <ol>
        <li>Installez une application d&apos;authentification (Google Authenticator, Microsoft Authenticator, FreeOTP…).</li>
        <li>Scannez ce code QR avec l&apos;application, ou saisissez la clé à la main.</li>
        <li>Entrez le code à 6 chiffres affiché pour confirmer.</li>
      </ol>
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={setup.qr} alt="Code QR à scanner avec l'application d'authentification" width={180} height={180} />
      <p>
        Clé : <code>{setup.secret?.match(/.{1,4}/g)?.join(" ")}</code>
      </p>
      <ActionForm action={enableTwoFactor} submitLabel="Confirmer et activer">
        <label>
          Code à 6 chiffres
          <input name="code" inputMode="numeric" autoComplete="one-time-code" maxLength={7} required placeholder="123456" />
        </label>
      </ActionForm>
    </div>
  );
}
