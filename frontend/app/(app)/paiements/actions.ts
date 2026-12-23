"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";

import { apiSend, field, type ActionState } from "@/lib/api";

const id = (v: string | null) => (v && /^\d+$/.test(v) ? v : null);

export async function createFee(_state: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "fees/", {
    label: field(form, "label"),
    amount: field(form, "amount"),
    school_year: id(field(form, "school_year")),
    school_class: id(field(form, "school_class")),
    due_date: field(form, "due_date"),
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/paiements");
  // Le panneau de création se referme : le message s'affiche en haut de la liste des frais.
  redirect("/paiements?vue=frais&cree=1");
}

export async function generateInvoices(_state: ActionState, form: FormData): Promise<ActionState> {
  const fee = id(field(form, "id"));
  if (!fee) return { error: "Frais inconnu." };
  const result = await apiSend("POST", `fees/${fee}/generate/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/paiements");
  const n = Number(result.data.created ?? 0);
  return { ok: true, message: n ? `${n} nouvelle(s) facture(s).` : "Tous les élèves ont déjà leur facture." };
}

export async function deleteFee(_state: ActionState, form: FormData): Promise<ActionState> {
  const fee = id(field(form, "id"));
  if (!fee) return { error: "Frais inconnu." };
  const result = await apiSend("DELETE", `fees/${fee}/`);
  if (!result.ok) return { error: result.error };
  revalidatePath("/paiements");
  return { ok: true };
}

export async function recordPayment(_state: ActionState, form: FormData): Promise<ActionState> {
  const invoice = id(field(form, "invoice"));
  if (!invoice) return { error: "Facture inconnue." };
  const result = await apiSend("POST", "payments/", {
    invoice: Number(invoice),
    amount: field(form, "amount"),
    method: field(form, "method"),
    note: field(form, "note") ?? "",
  });
  if (!result.ok) return { error: result.error };
  revalidatePath(`/paiements/facture/${invoice}`);
  revalidatePath("/paiements");
  return { ok: true, message: `Paiement enregistré, reçu n° ${result.data.receipt_number}.` };
}

export async function cancelPayment(_state: ActionState, form: FormData): Promise<ActionState> {
  const payment = id(field(form, "id"));
  const invoice = id(field(form, "invoice"));
  if (!payment || !invoice) return { error: "Paiement inconnu." };
  const result = await apiSend("POST", `payments/${payment}/cancel/`);
  if (!result.ok) return { error: result.error };
  revalidatePath(`/paiements/facture/${invoice}`);
  return { ok: true, message: "Paiement annulé." };
}

export async function payOnline(_state: ActionState, form: FormData): Promise<ActionState> {
  const invoice = id(field(form, "invoice"));
  if (!invoice) return { error: "Facture inconnue." };
  const amount = field(form, "amount");
  const result = await apiSend("POST", `invoices/${invoice}/pay-online/`, amount ? { amount } : {});
  if (!result.ok) return { error: result.error };
  const url = String(result.data.redirect_url ?? "");
  if (!/^https?:\/\//.test(url)) return { error: "Adresse de paiement invalide." };
  redirect(url);
}

export async function completeTestPayment(_state: ActionState, form: FormData): Promise<ActionState> {
  const ref = field(form, "reference");
  if (!ref || !/^[0-9a-f-]{36}$/i.test(ref)) return { error: "Paiement inconnu." };
  const result = await apiSend("POST", `payment-test/${ref}/`, { outcome: field(form, "outcome") });
  if (!result.ok) return { error: result.error };
  redirect(`/paiements/retour/${ref}`);
}
