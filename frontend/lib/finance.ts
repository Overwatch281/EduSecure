export type PaymentItem = {
  id: number;
  invoice: number;
  amount: string;
  method: string;
  method_label: string;
  status: "PENDING" | "SUCCEEDED" | "FAILED" | "CANCELLED";
  status_label: string;
  provider: string;
  note: string;
  receipt_number: number | null;
  created_at: string;
  paid_at: string | null;
};
export type Invoice = {
  id: number;
  fee: number;
  label: string;
  due_date: string;
  student: number;
  student_name: string;
  registration_number: string;
  class_name: string | null;
  amount: string;
  paid: string;
  balance: string;
  status: "PAID" | "PARTIAL" | "DUE" | "LATE";
  payments: PaymentItem[];
};
export type Summary = {
  expected: string;
  collected: string;
  outstanding: string;
  unpaid_count: number;
  currency: string;
  online: { enabled: boolean; label: string };
};

export const INVOICE_STATUS: Record<Invoice["status"], { label: string; chip: string }> = {
  PAID: { label: "Réglé", chip: "is-ok" },
  PARTIAL: { label: "Partiel", chip: "is-pending" },
  DUE: { label: "À payer", chip: "is-muted" },
  LATE: { label: "En retard", chip: "is-absent" },
};

export function money(value: string | number, currency: string) {
  const n = typeof value === "number" ? value : Number(value);
  try {
    return new Intl.NumberFormat("fr-FR", { style: "currency", currency, maximumFractionDigits: 2 }).format(n);
  } catch {
    return `${n.toLocaleString("fr-FR")} ${currency}`;
  }
}

/** Date sans heure (AAAA-MM-JJ), affichée sans décalage de fuseau. */
export function dayFr(iso: string) {
  const [y, m, d] = iso.slice(0, 10).split("-");
  return `${d}/${m}/${y}`;
}

export function percent(part: string, total: string) {
  const t = Number(total);
  return t > 0 ? Math.min(100, Math.round((Number(part) / t) * 100)) : 0;
}
