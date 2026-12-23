import Link from "next/link";
import { notFound } from "next/navigation";

import { PrintButton } from "@/components/PrintButton";
import { ApiError, apiGet } from "@/lib/api";
import { money, type PaymentItem } from "@/lib/finance";

type Receipt = PaymentItem & {
  label: string;
  student_name: string;
  registration_number: string;
  class_name: string;
  invoice_amount: string;
  balance: string | null;
  currency: string;
  received_by: string;
  provider_reference: string;
  reference: string;
  cancelled_at: string | null;
  cancelled_by: string;
  school: { name: string; address: string };
};

export default async function ReceiptPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const r = await apiGet<Receipt>(`payments/${id}/receipt/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const cur = r.currency;
  const when = new Date(r.paid_at ?? r.created_at).toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short" });

  return (
    <>
      <div className="no-print certificate-tools">
        <p className="breadcrumb">
          <Link href={`/paiements/facture/${r.invoice}`}>Facture</Link> / Reçu
        </p>
        <PrintButton />
      </div>
      <article className="receipt">
        <header>
          <div>
            <p className="receipt-school">{r.school.name}</p>
            {r.school.address && <p className="muted">{r.school.address}</p>}
          </div>
          <div className="receipt-number">
            <span className="muted">Reçu</span>
            <strong>n° {String(r.receipt_number).padStart(6, "0")}</strong>
          </div>
        </header>
        <h1>Reçu de paiement</h1>
        <dl className="receipt-lines">
          <dt>Élève</dt>
          <dd>
            {r.student_name} · matricule {r.registration_number}
            {r.class_name ? ` · ${r.class_name}` : ""}
          </dd>
          <dt>Objet</dt>
          <dd>{r.label}</dd>
          <dt>Date</dt>
          <dd>{when}</dd>
          <dt>Moyen</dt>
          <dd>
            {r.method_label}
            {r.note ? ` · ${r.note}` : ""}
          </dd>
          {r.received_by && (
            <>
              <dt>Encaissé par</dt>
              <dd>{r.received_by}</dd>
            </>
          )}
          {r.method === "ONLINE" && (
            <>
              <dt>Référence de la transaction</dt>
              <dd className="receipt-ref">{r.provider_reference || r.reference}</dd>
            </>
          )}
          <dt>Montant de la facture</dt>
          <dd>{money(r.invoice_amount, cur)}</dd>
          {r.balance !== null && (
            <>
              <dt>Reste à payer après ce paiement</dt>
              <dd>{money(r.balance, cur)}</dd>
            </>
          )}
        </dl>
        <p className="receipt-total">
          Montant reçu <strong>{money(r.amount, cur)}</strong>
        </p>
        {r.status === "CANCELLED" && (
          <p className="receipt-cancelled">
            Paiement annulé
            {r.cancelled_at && (
              <span>
                le {new Date(r.cancelled_at).toLocaleString("fr-FR", { dateStyle: "long", timeStyle: "short" })}
                {r.cancelled_by ? ` par ${r.cancelled_by}` : ""}
              </span>
            )}
          </p>
        )}
      </article>
    </>
  );
}
