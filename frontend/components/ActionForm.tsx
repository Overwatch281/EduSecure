"use client";

import { useActionState, useRef, useEffect, type ReactNode } from "react";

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

  return (
    <form ref={ref} action={formAction} className={className ?? "form"}>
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
