import { CircleAlert, CircleCheck, Coins, Plus, Receipt, Wallet } from "lucide-react";
import Link from "next/link";

import { ActionForm } from "@/components/ActionForm";
import { Stat } from "@/components/Stat";
import { apiGet, getMe, type Page } from "@/lib/api";
import { dayFr, INVOICE_STATUS, money, percent, type Invoice, type Summary } from "@/lib/finance";
import { isStaff } from "@/lib/session";

import { createFee, deleteFee, generateInvoices, payOnline } from "./actions";

type Fee = {
  id: number;
  label: string;
  amount: string;
  school_year_label: string;
  class_name: string | null;
  due_date: string;
  invoice_count: number;
  collected: string;
  expected: string;
};
type Year = { id: number; label: string; is_current: boolean };
type SchoolClass = { id: number; name: string; school_year: number };

function Progress({ value, total, label }: { value: string; total: string; label: string }) {
  const p = percent(value, total);
  return (
    <div className="pay-progress" role="img" aria-label={`${label} : ${p} %`}>
      <span style={{ width: `${p}%` }} />
    </div>
  );
}

export default async function PaymentsPage({
  searchParams,
}: {
  searchParams: Promise<{ vue?: string; classe?: string; impayes?: string; cree?: string }>;
}) {
  const me = await getMe();
  const staff = isStaff(me.role);
  const family = me.role === "PARENT" || me.role === "STUDENT";
  if (!staff && !family) {
    return (
      <>
        <h1>Paiements</h1>
        <p className="empty">Les paiements sont gérés par l&apos;administration et les familles.</p>
      </>
    );
  }
  const { vue = staff ? "factures" : "", classe = "", impayes = "", cree = "" } = await searchParams;
  const classId = /^\d+$/.test(classe) ? classe : "";
  const params = new URLSearchParams({ page_size: "200" });
  if (classId) params.set("school_class", classId);
  if (impayes === "1") params.set("unpaid", "true");

  const [summary, invoices] = await Promise.all([
    apiGet<Summary>("invoices/summary/"),
    apiGet<Page<Invoice>>(`invoices/?${params}`),
  ]);
  const cur = summary.currency;

  if (family) {
    const open = invoices.results.filter((i) => i.status !== "PAID");
    const done = invoices.results.filter((i) => i.status === "PAID");
    return (
      <>
        <h1>Paiements</h1>
        <div className="cards money-stats">
          <Stat
            value={money(summary.outstanding, cur)}
            label="reste à payer"
            icon={Wallet}
            tone={Number(summary.outstanding) ? "amber" : "teal"}
          />
          <Stat value={money(summary.collected, cur)} label="déjà payé" icon={CircleCheck} tone="teal" />
        </div>
        {!summary.online.enabled && (
          <p className="notice">
            Le paiement en ligne n&apos;est pas encore ouvert : réglez au secrétariat, votre reçu apparaîtra ici.
          </p>
        )}
        {invoices.results.length === 0 && <p className="empty">Aucun frais à régler pour l&apos;instant.</p>}
        {open.length > 0 && <h2>À régler</h2>}
        <ul className="invoice-grid">
          {open.map((i) => (
            <li key={i.id} className="card invoice-card">
              <div className="invoice-head">
                <div>
                  <strong>{i.label}</strong>
                  <span className="muted">
                    {i.student_name} · échéance {dayFr(i.due_date)}
                  </span>
                </div>
                <span className={`status-chip ${INVOICE_STATUS[i.status].chip}`}>{INVOICE_STATUS[i.status].label}</span>
              </div>
              <div className="invoice-amounts">
                <span className="invoice-balance">{money(i.balance, cur)}</span>
                <span className="muted">à payer sur {money(i.amount, cur)}</span>
              </div>
              <Progress value={i.paid} total={i.amount} label="Déjà payé" />
              <div className="invoice-actions">
                {summary.online.enabled && (
                  <ActionForm action={payOnline} submitLabel={`Payer ${money(i.balance, cur)}`} className="inline-form">
                    <input type="hidden" name="invoice" value={i.id} />
                  </ActionForm>
                )}
                <Link href={`/paiements/facture/${i.id}`}>Détail et reçus</Link>
              </div>
            </li>
          ))}
        </ul>
        {done.length > 0 && (
          <>
            <h2>Réglés</h2>
            <ul className="invoice-grid">
              {done.map((i) => (
                <li key={i.id} className="card invoice-card is-paid">
                  <div className="invoice-head">
                    <div>
                      <strong>{i.label}</strong>
                      <span className="muted">
                        {i.student_name} · {money(i.amount, cur)}
                      </span>
                    </div>
                    <span className="status-chip is-ok">Réglé</span>
                  </div>
                  <div className="invoice-actions">
                    {i.payments
                      .filter((p) => p.status === "SUCCEEDED")
                      .map((p) => (
                        <Link key={p.id} href={`/paiements/recu/${p.id}`}>
                          <Receipt size={15} aria-hidden="true" /> Reçu n° {p.receipt_number}
                        </Link>
                      ))}
                  </div>
                </li>
              ))}
            </ul>
          </>
        )}
      </>
    );
  }

  const [fees, years, classes] = await Promise.all([
    apiGet<Page<Fee>>("fees/?page_size=200"),
    apiGet<Page<Year>>("school-years/?page_size=50"),
    apiGet<Page<SchoolClass>>("classes/?page_size=200"),
  ]);
  const current = years.results.find((y) => y.is_current) ?? years.results[0];
  const rate = percent(summary.collected, summary.expected);

  return (
    <>
      <h1>Paiements</h1>
      <div className="cards money-stats">
        <Stat value={money(summary.expected, cur)} label="attendu" icon={Coins} />
        <Stat value={money(summary.collected, cur)} label={`encaissé (${rate} %)`} icon={CircleCheck} tone="teal" />
        <Stat
          value={money(summary.outstanding, cur)}
          label={`reste à encaisser · ${summary.unpaid_count} facture(s)`}
          icon={CircleAlert}
          tone={summary.unpaid_count ? "amber" : "teal"}
          href="?vue=factures&impayes=1"
        />
      </div>
      <p className="muted pay-online-state">
        Paiement en ligne : {summary.online.enabled ? <strong>{summary.online.label}</strong> : "non configuré"}
      </p>

      <nav className="tabs" aria-label="Paiements">
        <Link href="?vue=factures" aria-current={vue !== "frais" ? "page" : undefined}>
          Factures <span className="tab-count">{invoices.count}</span>
        </Link>
        <Link href="?vue=frais" aria-current={vue === "frais" ? "page" : undefined}>
          Frais <span className="tab-count">{fees.count}</span>
        </Link>
      </nav>

      {vue === "frais" ? (
        <>
          {cree && (
            <p className="success" role="status">
              Frais créé : les factures ont été envoyées aux familles concernées.
            </p>
          )}
          <details className="editor create-panel" open={fees.count === 0}>
            <summary>
              <Plus size={18} aria-hidden="true" /> Nouveau frais
            </summary>
            <ActionForm action={createFee} submitLabel="Créer et facturer">
              <label>
                Libellé
                <input name="label" required maxLength={120} placeholder="Scolarité 1er trimestre" />
              </label>
              <label>
                Montant ({cur})
                <input name="amount" type="number" min="1" step="1" required inputMode="numeric" />
              </label>
              <label>
                Année scolaire
                <select name="school_year" defaultValue={current?.id} required>
                  {years.results.map((y) => (
                    <option key={y.id} value={y.id}>
                      {y.label}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Classe
                <select name="school_class" defaultValue="">
                  <option value="">Toutes les classes</option>
                  {classes.results.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Échéance
                <input name="due_date" type="date" required />
              </label>
            </ActionForm>
          </details>
          {fees.results.length === 0 ? (
            <p className="empty">Aucun frais pour l&apos;instant.</p>
          ) : (
            <ul className="invoice-grid">
              {fees.results.map((f) => (
                <li key={f.id} className="card invoice-card">
                  <div className="invoice-head">
                    <div>
                      <strong>{f.label}</strong>
                      <span className="muted">
                        {f.class_name ?? "Toutes les classes"} · {f.school_year_label} · échéance {dayFr(f.due_date)}
                      </span>
                    </div>
                    <span className="kind-tag">{money(f.amount, cur)}</span>
                  </div>
                  <div className="invoice-amounts">
                    <span className="invoice-balance">{money(f.collected, cur)}</span>
                    <span className="muted">
                      encaissés sur {money(f.expected, cur)} · {f.invoice_count} élève(s)
                    </span>
                  </div>
                  <Progress value={f.collected} total={f.expected} label="Encaissé" />
                  <div className="invoice-actions">
                    <Link href={`?vue=factures&impayes=1`}>Voir les impayés</Link>
                    <ActionForm
                      action={generateInvoices}
                      submitLabel="Facturer les nouveaux élèves"
                      className="inline-form secondary-form"
                    >
                      <input type="hidden" name="id" value={f.id} />
                    </ActionForm>
                    {Number(f.collected) === 0 && (
                      <ActionForm
                        action={deleteFee}
                        submitLabel="Supprimer"
                        confirmLabel="Confirmer la suppression"
                        className="inline-form secondary-form"
                      >
                        <input type="hidden" name="id" value={f.id} />
                      </ActionForm>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </>
      ) : (
        <>
          <form className="search">
            <input type="hidden" name="vue" value="factures" />
            <select name="classe" defaultValue={classId} aria-label="Classe">
              <option value="">Toutes les classes</option>
              {classes.results.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
            <label className="check">
              <input type="checkbox" name="impayes" value="1" defaultChecked={impayes === "1"} /> Impayés seulement
            </label>
            <button type="submit">Filtrer</button>
          </form>
          {invoices.results.length === 0 ? (
            <p className="empty">Aucune facture.</p>
          ) : (
            <div className="table-wrap">
              <table className="card-table">
                <thead>
                  <tr>
                    <th>Élève</th>
                    <th>Classe</th>
                    <th>Frais</th>
                    <th>Échéance</th>
                    <th>Montant</th>
                    <th>Reste</th>
                    <th>État</th>
                    <th>
                      <span className="sr-only">Actions</span>
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {invoices.results.map((i) => (
                    <tr key={i.id}>
                      <td className="ct-title" data-label="Élève">
                        {i.student_name}
                        <span className="muted small-id">{i.registration_number}</span>
                      </td>
                      <td data-label="Classe">{i.class_name ?? "—"}</td>
                      <td className="invoice-fee" data-label="Frais">
                        {i.label}
                      </td>
                      <td className="nowrap" data-label="Échéance">
                        {dayFr(i.due_date)}
                      </td>
                      <td className="nowrap" data-label="Montant">
                        {money(i.amount, cur)}
                      </td>
                      <td className="nowrap" data-label="Reste">
                        <strong>{money(i.balance, cur)}</strong>
                      </td>
                      <td data-label="État">
                        <span className={`status-chip ${INVOICE_STATUS[i.status].chip}`}>
                          {INVOICE_STATUS[i.status].label}
                        </span>
                      </td>
                      <td data-label="">
                        <Link className="button secondary small" href={`/paiements/facture/${i.id}`}>
                          {i.status === "PAID" ? "Détail" : "Encaisser"}
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </>
  );
}
