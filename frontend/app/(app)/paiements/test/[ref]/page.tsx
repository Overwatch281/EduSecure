import { FlaskConical } from "lucide-react";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet } from "@/lib/api";
import { money, type PaymentItem } from "@/lib/finance";

import { completeTestPayment } from "../../actions";

/** Page de paiement simulée (prestataire « test ») : sert aux essais tant qu'aucun vrai prestataire n'est branché. */
export default async function TestCheckoutPage({ params }: { params: Promise<{ ref: string }> }) {
  const { ref } = await params;
  if (!/^[0-9a-f-]{36}$/i.test(ref)) notFound();
  const p = await apiGet<PaymentItem & { label: string }>(`payment-status/${ref}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const summary = await apiGet<{ currency: string }>("invoices/summary/");
  return (
    <div className="card checkout-test">
      <span className="stat-icon tone-violet" aria-hidden="true">
        <FlaskConical size={22} />
      </span>
      <h1>Paiement de test</h1>
      <p className="notice">Aucun argent n&apos;est débité : cette page simule le prestataire de paiement.</p>
      <p>
        {p.label} · <strong>{money(p.amount, summary.currency)}</strong>
      </p>
      {p.status === "PENDING" ? (
        <div className="toolbar-actions">
          <ActionForm action={completeTestPayment} submitLabel="Simuler un paiement réussi" className="inline-form">
            <input type="hidden" name="reference" value={ref} />
            <input type="hidden" name="outcome" value="success" />
          </ActionForm>
          <ActionForm
            action={completeTestPayment}
            submitLabel="Simuler un échec"
            className="inline-form secondary-form"
          >
            <input type="hidden" name="reference" value={ref} />
            <input type="hidden" name="outcome" value="failure" />
          </ActionForm>
        </div>
      ) : (
        <p className="muted">Ce paiement est déjà terminé ({p.status_label}).</p>
      )}
    </div>
  );
}
