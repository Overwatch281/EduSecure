import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe } from "@/lib/api";

import { changePassword, disableTwoFactor, logoutEverywhere } from "./actions";
import { TwoFactorSetup } from "./TwoFactorSetup";

type HistoryEntry = {
  timestamp: string;
  action: string;
  action_label: string;
  ip_address: string | null;
  user_agent: string;
};

function device(userAgent: string) {
  if (!userAgent) return "—";
  const os = /Windows/.test(userAgent)
    ? "Windows"
    : /Android/.test(userAgent)
      ? "Android"
      : /iPhone|iPad/.test(userAgent)
        ? "iPhone / iPad"
        : /Mac OS/.test(userAgent)
          ? "Mac"
          : /Linux/.test(userAgent)
            ? "Linux"
            : "";
  const browser = /Edg\//.test(userAgent)
    ? "Edge"
    : /Firefox\//.test(userAgent)
      ? "Firefox"
      : /Chrome\//.test(userAgent)
        ? "Chrome"
        : /Safari\//.test(userAgent)
          ? "Safari"
          : "";
  return [browser, os].filter(Boolean).join(" sur ") || userAgent.slice(0, 40);
}

export default async function SecurityPage() {
  const [me, history] = await Promise.all([getMe(), apiGet<HistoryEntry[]>("auth/login-history/")]);

  return (
    <>
      <h1>Sécurité du compte</h1>

      <section className="admin-section">
        <h2>Mot de passe</h2>
        <ActionForm action={changePassword} submitLabel="Changer le mot de passe">
          <label>
            Mot de passe actuel
            <input name="current_password" type="password" autoComplete="current-password" required />
          </label>
          <label>
            Nouveau mot de passe
            <input name="new_password" placeholder="12 caractères minimum" type="password" autoComplete="new-password" minLength={12} required />
          </label>
          <label>
            Confirmation
            <input name="confirm" type="password" autoComplete="new-password" minLength={12} required />
          </label>
        </ActionForm>
      </section>

      <section className="admin-section">
        <h2>Double authentification</h2>
        {me.totp_enabled ? (
          <>
            <p className="success">Active : un code de votre téléphone est demandé à chaque connexion.</p>
            <ActionForm action={disableTwoFactor} submitLabel="Désactiver" confirmLabel="Confirmer la désactivation">
              <label>
                Mot de passe
                <input name="password" type="password" autoComplete="current-password" required />
              </label>
              <label>
                Code à 6 chiffres
                <input name="code" inputMode="numeric" autoComplete="one-time-code" maxLength={7} required />
              </label>
            </ActionForm>
          </>
        ) : (
          <>
            <p className="muted">
              Recommandée pour la direction et les enseignants : même avec votre mot de passe, personne ne peut se
              connecter sans votre téléphone.
            </p>
            <TwoFactorSetup />
          </>
        )}
      </section>

      <section className="admin-section">
        <h2>Appareils connectés</h2>
        <p className="muted">
          Si vous avez oublié de vous déconnecter sur un ordinateur partagé, ou en cas de doute, déconnectez toutes les
          sessions, y compris celle-ci.
        </p>
        <ActionForm action={logoutEverywhere} submitLabel="Déconnecter tous les appareils" confirmLabel="Confirmer">
          <span />
        </ActionForm>
      </section>

      <section className="admin-section">
        <h2>Dernières connexions</h2>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Événement</th>
                <th>Adresse IP</th>
                <th>Appareil</th>
              </tr>
            </thead>
            <tbody>
              {history.map((h, i) => (
                <tr key={i}>
                  <td>{new Date(h.timestamp).toLocaleString("fr-FR")}</td>
                  <td className={h.action === "LOGIN" ? undefined : "error"}>{h.action_label}</td>
                  <td>{h.ip_address ?? "—"}</td>
                  <td>{device(h.user_agent)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
