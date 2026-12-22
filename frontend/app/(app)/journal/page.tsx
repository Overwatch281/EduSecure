import { notFound } from "next/navigation";

import { apiGet, ApiError, type Page } from "@/lib/api";

type AuditEntry = {
  id: number;
  timestamp: string;
  username: string;
  action: string;
  action_label: string;
  target_repr: string;
  details: {
    username?: unknown;
    origine?: unknown;
    fichier?: unknown;
    sauvegarde?: unknown;
    etape?: unknown;
    motif?: unknown;
  };
  ip_address: string | null;
};

const ACTIONS = [
  ["LOGIN", "Connexion"],
  ["LOGIN_FAILED", "Échec de connexion"],
  ["LOGOUT", "Déconnexion"],
  ["PASSWORD_CHANGE", "Changement de mot de passe"],
  ["CREATE", "Création"],
  ["UPDATE", "Modification"],
  ["DELETE", "Suppression"],
  ["DEACTIVATE", "Désactivation"],
  ["REACTIVATE", "Réactivation"],
  ["DOWNLOAD", "Téléchargement"],
  ["ACCESS_DENIED", "Accès refusé"],
  ["ACCOUNT_LOCKED", "Compte verrouillé"],
  ["ACCOUNT_UNLOCKED", "Compte déverrouillé"],
  ["PASSWORD_RESET", "Réinitialisation du mot de passe"],
  ["TWO_FACTOR_ENABLED", "Double authentification activée"],
  ["TWO_FACTOR_DISABLED", "Double authentification désactivée"],
  ["SESSIONS_REVOKED", "Déconnexion de tous les appareils"],
  ["BACKUP_CREATED", "Sauvegarde créée"],
  ["BACKUP_RESTORED", "Sauvegarde restaurée"],
];

export default async function AuditPage({ searchParams }: { searchParams: Promise<{ action?: string }> }) {
  const { action = "" } = await searchParams;
  const known = ACTIONS.some(([value]) => value === action);
  let data: Page<AuditEntry>;
  try {
    data = await apiGet<Page<AuditEntry>>(`audit-logs/${known ? `?action=${action}` : ""}`);
  } catch (error) {
    if (error instanceof ApiError && error.status === 403) notFound();
    throw error;
  }

  return (
    <>
      <h1>Journal d&apos;audit</h1>
      <p className="muted">
        Les 50 dernières actions enregistrées ({data.count} au total avec ce filtre). Ce journal ne peut pas être
        modifié.
      </p>
      <form className="search">
        <select name="action" defaultValue={known ? action : ""} aria-label="Filtrer par action">
          <option value="">Toutes les actions</option>
          {ACTIONS.map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
        <button type="submit">Filtrer</button>
      </form>
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Utilisateur</th>
              <th>Action</th>
              <th>Élément</th>
              <th>Adresse IP</th>
            </tr>
          </thead>
          <tbody>
            {data.results.map((e) => (
              <tr key={e.id}>
                <td>{new Date(e.timestamp).toLocaleString("fr-FR")}</td>
                <td>
                  {e.username ||
                    (typeof e.details?.username === "string" && e.details.username ? (
                      <span className="muted">tentative : {e.details.username}</span>
                    ) : e.details?.origine === "commande" ? (
                      <span className="muted">serveur (commande)</span>
                    ) : (
                      "—"
                    ))}
                </td>
                <td>
                  {e.action_label}
                  {typeof e.details?.etape === "string" && <span className="muted"> ({e.details.etape})</span>}
                  {typeof e.details?.motif === "string" && e.action !== "LOGIN_FAILED" && (
                    <span className="muted"> ({e.details.motif})</span>
                  )}
                </td>
                <td>
                  {e.target_repr ||
                    [e.details?.fichier, e.details?.sauvegarde].find((v): v is string => typeof v === "string") ||
                    "—"}
                </td>
                <td>{e.ip_address ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
