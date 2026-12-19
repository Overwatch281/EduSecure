"use server";

import { revalidatePath } from "next/cache";
import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import { apiSend, field, type ActionState } from "@/lib/api";
import { ACCESS_COOKIE, REFRESH_COOKIE } from "@/lib/session";

export type SetupState = ActionState & { secret?: string; qr?: string };

export async function changePassword(_s: ActionState, form: FormData): Promise<ActionState> {
  if (field(form, "new_password") !== field(form, "confirm")) {
    return { error: "Les deux nouveaux mots de passe ne correspondent pas." };
  }
  const result = await apiSend("POST", "auth/password/", {
    current_password: field(form, "current_password") ?? "",
    new_password: field(form, "new_password") ?? "",
  });
  if (!result.ok) return { error: result.error };
  return { ok: true, message: "Mot de passe modifié." };
}

export async function startTwoFactor(): Promise<SetupState> {
  const result = await apiSend("POST", "auth/2fa/setup/");
  if (!result.ok) return { error: result.error };
  const { secret, qr_svg } = result.data as { secret: string; qr_svg: string };
  // On n'accepte qu'une image SVG encodée, produite par notre backend.
  if (!qr_svg.startsWith("data:image/svg+xml")) return { error: "Code QR invalide." };
  return { ok: true, secret, qr: qr_svg };
}

export async function enableTwoFactor(_s: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "auth/2fa/enable/", { code: field(form, "code") ?? "" });
  if (!result.ok) return { error: result.error };
  revalidatePath("/securite");
  return { ok: true, message: "Double authentification activée." };
}

export async function disableTwoFactor(_s: ActionState, form: FormData): Promise<ActionState> {
  const result = await apiSend("POST", "auth/2fa/disable/", {
    password: field(form, "password") ?? "",
    code: field(form, "code") ?? "",
  });
  if (!result.ok) return { error: result.error };
  revalidatePath("/securite");
  return { ok: true, message: "Double authentification désactivée." };
}

export async function logoutEverywhere(): Promise<ActionState> {
  const result = await apiSend("POST", "auth/logout-all/");
  if (!result.ok) return { error: result.error };
  const store = await cookies();
  store.delete(ACCESS_COOKIE);
  store.delete(REFRESH_COOKIE);
  redirect("/login?raison=appareils");
}
