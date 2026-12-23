import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe, type Page } from "@/lib/api";
import { ROLE_LABELS, isStaff, type Role } from "@/lib/session";

import { createUser, resetPassword, resetTwoFactor, setUserActive, unlockUser } from "../actions";

type User = {
  id: number;
  username: string;
  first_name: string;
  last_name: string;
  email: string;
  role: Role;
  is_active: boolean;
  is_locked: boolean;
  totp_enabled: boolean;
  last_login: string | null;
};

export default async function AccountsPage({ searchParams }: { searchParams: Promise<{ role?: string; q?: string }> }) {
  const me = await getMe();
  if (!isStaff(me.role)) notFound();
  const { role = "", q = "" } = await searchParams;
  const safeRole = role in ROLE_LABELS ? role : "";
  const users = await apiGet<Page<User>>(
    `users/?page_size=200${safeRole ? `&role=${safeRole}` : ""}${q ? `&q=${encodeURIComponent(q.slice(0, 80))}` : ""}`,
  );
  const roles = Object.entries(ROLE_LABELS).filter(([value]) => me.role === "ADMIN" || value !== "ADMIN");

  return (
    <>
      <h1>Comptes utilisateurs</h1>
      <h2>Créer un compte</h2>
      <ActionForm action={createUser} submitLabel="Créer le compte">
        <label>
          Identifiant
          <input name="username" required maxLength={150} autoComplete="off" />
        </label>
        <label>
          Prénom
          <input name="first_name" maxLength={150} />
        </label>
        <label>
          Nom
          <input name="last_name" maxLength={150} />
        </label>
        <label>
          E-mail
          <input name="email" type="email" maxLength={254} />
        </label>
        <label>
          Téléphone
          <input name="phone" maxLength={30} />
        </label>
        <label>
          Rôle
          <select name="role" required defaultValue="">
            <option value="" disabled>
              Choisir
            </option>
            {roles.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Mot de passe provisoire
          <input
            name="password"
            placeholder="12 caractères minimum"
            type="password"
            required
            minLength={12}
            autoComplete="new-password"
          />
        </label>
      </ActionForm>

      <form className="search">
        <input
          type="search"
          name="q"
          defaultValue={q}
          maxLength={80}
          placeholder="Nom, identifiant ou e-mail"
          aria-label="Rechercher un compte"
        />
        <select name="role" defaultValue={safeRole} aria-label="Filtrer par rôle">
          <option value="">Tous les rôles</option>
          {roles.map(([value, label]) => (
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
              <th>Identifiant</th>
              <th>Nom</th>
              <th>Rôle</th>
              <th>Dernière connexion</th>
              <th>Statut</th>
              <th>Sécurité</th>
              <th>Nouveau mot de passe</th>
            </tr>
          </thead>
          <tbody>
            {users.results.map((u) => (
              <tr key={u.id}>
                <td>{u.username}</td>
                <td>
                  {u.first_name} {u.last_name}
                  {u.email && <div className="muted">{u.email}</div>}
                </td>
                <td>{ROLE_LABELS[u.role]}</td>
                <td>{u.last_login ? new Date(u.last_login).toLocaleString("fr-FR") : "Jamais"}</td>
                <td>
                  {u.id === me.id ? (
                    "Vous"
                  ) : (
                    <ActionForm
                      action={setUserActive}
                      submitLabel={u.is_active ? "Désactiver" : "Réactiver"}
                      confirmLabel={u.is_active ? "Confirmer" : undefined}
                      className="inline-form"
                    >
                      <input type="hidden" name="id" value={u.id} />
                      <input type="hidden" name="active" value={u.is_active ? "false" : "true"} />
                      <span className={u.is_active ? "success" : "error"}>{u.is_active ? "Actif" : "Inactif"}</span>
                    </ActionForm>
                  )}
                </td>
                <td>
                  {u.is_locked && (
                    <ActionForm action={unlockUser} submitLabel="Déverrouiller" className="inline-form">
                      <input type="hidden" name="id" value={u.id} />
                      <span className="error">Verrouillé</span>
                    </ActionForm>
                  )}
                  {u.totp_enabled && u.id !== me.id && (
                    <ActionForm
                      action={resetTwoFactor}
                      submitLabel="Retirer la 2FA"
                      confirmLabel="Confirmer"
                      className="inline-form"
                    >
                      <input type="hidden" name="id" value={u.id} />
                      <span className="success">2FA</span>
                    </ActionForm>
                  )}
                  {u.totp_enabled && u.id === me.id && <span className="success">2FA</span>}
                  {!u.is_locked && !u.totp_enabled && <span className="muted">—</span>}
                </td>
                <td>
                  <ActionForm action={resetPassword} submitLabel="Changer" className="inline-form">
                    <input type="hidden" name="id" value={u.id} />
                    <input
                      name="password"
                      type="password"
                      required
                      minLength={12}
                      autoComplete="new-password"
                      aria-label={`Nouveau mot de passe pour ${u.username}`}
                    />
                  </ActionForm>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
