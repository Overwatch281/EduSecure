"use client";

import { startTransition, useActionState, useEffect, useRef, type FormEvent, type ReactNode } from "react";

import type { ActionState } from "@/lib/api";

type Props = {
  action: (state: ActionState, form: FormData) => Promise<ActionState>;
  submitLabel: string;
  children: ReactNode;
  className?: string;
  resetOnSuccess?: boolean;
};

/** Formulaire relié à une Server Action, qui affiche l'erreur ou la confirmation renvoyée. */
export function ActionForm({ action, submitLabel, children, className, resetOnSuccess = true }: Props) {
  const [state, formAction, pending] = useActionState(action, {});
  const ref = useRef<HTMLFormElement>(null);

  useEffect(() => {
    if (state.ok && resetOnSuccess) ref.current?.reset();
  }, [state, resetOnSuccess]);

  // React vide les champs après chaque action de formulaire, même en cas d'erreur.
  // On soumet nous-mêmes pour garder la saisie quand le serveur refuse.
  function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    startTransition(() => formAction(data));
  }

  return (
    <form ref={ref} action={formAction} onSubmit={onSubmit} className={className ?? "form"}>
      {children}
      <div className="form-actions">
        <button type="submit" disabled={pending}>
          {pending ? "Enregistrement…" : submitLabel}
        </button>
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
