"use client";

import { startTransition, useActionState, useEffect, useRef, useState, type FormEvent, type ReactNode } from "react";

import type { ActionState } from "@/lib/api";

type Props = {
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
  submitLabel: ReactNode;
  children: ReactNode;
  className?: string;
  resetOnSuccess?: boolean;
  /** Pour une action irréversible : le premier clic affiche ce libellé, le second exécute l'action. */
  confirmLabel?: string;
  /** Nom accessible du bouton quand son libellé visible est un symbole (↑, ↓). */
  submitAriaLabel?: string;
  /** Bouton inactif (par exemple « monter » sur le premier élément). */
  disabled?: boolean;
};

/** Formulaire relié à une Server Action, qui affiche l'erreur ou la confirmation renvoyée. */
export function ActionForm({
  action,
  submitLabel,
  children,
  className,
  resetOnSuccess = true,
  confirmLabel,
  submitAriaLabel,
  disabled,
}: Props) {
  const [state, formAction, pending] = useActionState(action, {});
  const ref = useRef<HTMLFormElement>(null);
  const [armed, setArmed] = useState(false);

  useEffect(() => {
    if (state.ok && resetOnSuccess) ref.current?.reset();
  }, [state, resetOnSuccess]);

  // React vide les champs après chaque action de formulaire, même en cas d'erreur.
  // On soumet nous-mêmes pour garder la saisie quand le serveur refuse.
  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (confirmLabel && !armed) {
      setArmed(true);
      return;
    }
    setArmed(false);
    const data = new FormData(event.currentTarget);
    startTransition(() => formAction(data));
  }

  return (
    <form ref={ref} action={formAction} onSubmit={onSubmit} className={className ?? "form"}>
      {children}
      <div className="form-actions">
        <button
          type="submit"
          disabled={pending || disabled}
          className={armed ? "danger" : undefined}
          aria-label={armed ? undefined : submitAriaLabel}
          title={armed ? undefined : submitAriaLabel}
        >
          {pending ? "Enregistrement…" : armed ? confirmLabel : submitLabel}
        </button>
        {armed && (
          <button type="button" className="link" onClick={() => setArmed(false)}>
            Annuler
          </button>
        )}
        {state.error && (
          <span className="error" role="alert">
            {state.error}
          </span>
        )}
        {state.ok && state.message && <span className="success">{state.message}</span>}
      </div>
    </form>
  );
}
