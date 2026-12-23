import { CircleCheck, CircleX, Clock } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ApiError, apiGet } from "@/lib/api";
import { money, type PaymentItem } from "@/lib/finance";

/** Retour du prestataire : l'état affiché vient toujours du serveur, jamais de l'adresse de retour. */
export default async function PaymentReturnPage({ params }: { params: Promise<{ ref: string }> }) {
  const { ref } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(ref)) notFound();
  const p = await apiGet<PaymentItem & { label: string }>(`payment-status/${ref}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const { currency } = await apiGet<{ currency: string }>("invoices/summary/");
  const ok = p.status === "SUCCEEDED";
  const pending = p.status === "PENDING";
  const Icon = ok ? CircleCheck : pending ? Clock : CircleX;
  return (
    <div className="card checkout-test" aria-live="polite">
      <span className={`stat-icon ${ok ? "tone-teal" : pending ? "tone-amber" : "tone-red"}`} aria-hidden="true">
        <Icon size={22} />
      </span>
      <h1>{ok ? "Paiement réussi" : pending ? "Paiement en cours de confirmation" : "Paiement non abouti"}</h1>
      <p>
        {p.label} · <strong>{money(p.amount, currency)}</strong>
      </p>
      <p className="muted">
        {ok
          ? "Merci ! Votre reçu est disponible."
          : pending
            ? "La confirmation du prestataire peut prendre quelques minutes. Rechargez cette page un peu plus tard."
            : "Aucun montant n'a été encaissé. Vous pouvez réessayer depuis la page Paiements."}
      </p>
      <div className="toolbar-actions">
        {ok && (
          <Link className="button" href={`/paiements/recu/${p.id}`}>
            Voir le reçu
          </Link>
        )}
        <Link className="button secondary" href="/paiements">
          Retour aux paiements
        </Link>
      </div>
    </div>
  );
}
