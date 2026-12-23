import { Receipt } from "lucide-react";
import Link from "next/link";
import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { ApiError, apiGet, getMe } from "@/lib/api";
import { dayFr, INVOICE_STATUS, money, percent, type Invoice, type Summary } from "@/lib/finance";
import { isStaff } from "@/lib/session";

import { cancelPayment, payOnline, recordPayment } from "../../actions";

export default async function InvoicePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!/^\d+$/.test(id)) notFound();
  const [me, summary] = await Promise.all([getMe(), apiGet<Summary>("invoices/summary/")]);
  const inv = await apiGet<Invoice>(`invoices/${id}/`).catch((e) => {
    if (e instanceof ApiError && e.status === 404) notFound();
    throw e;
  });
  const staff = isStaff(me.role);
  const cur = summary.currency;
  const status = INVOICE_STATUS[inv.status];
  const open = Number(inv.balance) > 0;

  return (
    <>
      <p className="breadcrumb">
        <Link href="/paiements">Paiements</Link> / {inv.label}
      </p>
      <div className="section-head">
        <h1>{inv.label}</h1>
        <span className={`status-chip ${status.chip}`}>{status.label}</span>
      </div>
      <p className="muted">
        {inv.student_name}
        {inv.class_name ? ` · ${inv.class_name}` : ""} · échéance {dayFr(inv.due_date)}
      </p>

      <div className="card invoice-card invoice-detail">
        <div className="invoice-amounts">
          <span className="invoice-balance">{money(inv.balance, cur)}</span>
          <span className="muted">
            reste à payer · {money(inv.paid, cur)} payés sur {money(inv.amount, cur)}
          </span>
        </div>
        <div className="pay-progress" role="img" aria-label={`Déjà payé : ${percent(inv.paid, inv.amount)} %`}>
          <span style={{ width: `${percent(inv.paid, inv.amount)}%` }} />
        </div>
        {open && !staff && summary.online.enabled && (
          <ActionForm action={payOnline} submitLabel="Payer en ligne" className="form pay-form">
            <input type="hidden" name="invoice" value={inv.id} />
            <label>
              Montant ({cur})
              <input
                name="amount"
                type="number"
                min="1"
                max={Number(inv.balance)}
                step="1"
                defaultValue={Number(inv.balance)}
                inputMode="numeric"
              />
            </label>
          </ActionForm>
        )}
      </div>

      {staff && open && (
        <section className="card" aria-labelledby="encaisser">
          <h2 id="encaisser">Encaisser un paiement</h2>
          <ActionForm
            // Une annulation remet le formulaire à zéro, pour ne pas laisser le message du dernier encaissement.
            key={inv.payments.filter((p) => p.status === "CANCELLED").length}
            action={recordPayment}
            submitLabel="Enregistrer et émettre le reçu"
          >
            <input type="hidden" name="invoice" value={inv.id} />
            <label>
              Montant ({cur})
              <input
                name="amount"
                type="number"
                min="1"
                max={Number(inv.balance)}
                step="1"
                required
                defaultValue={Number(inv.balance)}
                inputMode="numeric"
              />
            </label>
            <label>
              Moyen
              <select name="method" defaultValue="CASH">
                <option value="CASH">Espèces</option>
                <option value="MOBILE_MONEY">Mobile Money (au guichet)</option>
                <option value="BANK">Virement ou chèque</option>
              </select>
            </label>
            <label>
              Remarque
              <input name="note" maxLength={200} placeholder="N° de chèque, de transaction…" />
            </label>
          </ActionForm>
        </section>
      )}

      <h2>Historique</h2>
      {inv.payments.length === 0 ? (
        <p className="empty">Aucun paiement pour l&apos;instant.</p>
      ) : (
        <ul className="pay-history card">
          {inv.payments.map((p) => (
            <li key={p.id}>
              <span className="pay-amount">{money(p.amount, cur)}</span>
              <span className="muted">
                {p.method_label} · {new Date(p.paid_at ?? p.created_at).toLocaleDateString("fr-FR")}
                {p.note ? ` · ${p.note}` : ""}
              </span>
              <span
                className={`status-chip ${p.status === "SUCCEEDED" ? "is-ok" : p.status === "FAILED" ? "is-absent" : "is-muted"}`}
              >
                {p.status_label}
              </span>
              <span className="pay-links">
                {p.status === "SUCCEEDED" && (
                  <Link href={`/paiements/recu/${p.id}`}>
                    <Receipt size={15} aria-hidden="true" /> Reçu n° {p.receipt_number}
                  </Link>
                )}
                {staff && p.status === "SUCCEEDED" && p.method !== "ONLINE" && (
                  <ActionForm
                    action={cancelPayment}
                    submitLabel="Annuler le paiement"
                    confirmLabel="Oui, annuler le paiement"
                    className="inline-form secondary-form"
                  >
                    <input type="hidden" name="id" value={p.id} />
                    <input type="hidden" name="invoice" value={inv.id} />
                  </ActionForm>
                )}
              </span>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
