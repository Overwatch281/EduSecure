import { ShieldCheck } from "lucide-react";
import { cookies } from "next/headers";
import Link from "next/link";

import { ActionForm } from "@/components/ActionForm";
import { ThemeToggle } from "@/components/ThemeToggle";
import { getMe } from "@/lib/api";
import { ROLE_LABELS } from "@/lib/session";
import { parseTheme, THEME_COOKIE } from "@/lib/theme";

import { removeAvatar, updateContact, uploadAvatar } from "./actions";

export default async function ProfilePage() {
  const me = await getMe();
  const theme = parseTheme((await cookies()).get(THEME_COOKIE)?.value);
  const name = `${me.first_name} ${me.last_name}`.trim() || me.username;
  const initials = name
    .split(/\s+/)
    .map((p) => p[0])
    .join("")
    .slice(0, 2)
    .toUpperCase();

  return (
    <>
      <div className="profile-head">
        {me.has_avatar ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            className="avatar-xl"
            src={`/api/avatar?v=${encodeURIComponent(me.avatar_version ?? "")}`}
            alt="Ma photo de profil"
            width={96}
            height={96}
          />
        ) : (
          <span className="avatar-xl" aria-hidden="true">
            {initials}
          </span>
        )}
        <div>
          <h1>{name}</h1>
          <p className="muted">
            {ROLE_LABELS[me.role]} · identifiant <strong>{me.username}</strong>
          </p>
        </div>
      </div>

      <div className="profile-grid">
        <section className="card" aria-labelledby="photo-title">
          <h2 id="photo-title">Photo de profil</h2>
          <p className="muted">JPEG, PNG ou WebP, 3 Mo au plus. L&apos;image est recadrée en carré et nettoyée.</p>
          {/* La clé recrée le formulaire après chaque changement de photo, ce qui efface un ancien message. */}
          <ActionForm key={me.avatar_version || "aucune"} action={uploadAvatar} submitLabel="Envoyer la photo">
            <label>
              Image
              <input type="file" name="avatar" accept="image/jpeg,image/png,image/webp" required />
            </label>
          </ActionForm>
          {me.has_avatar && (
            <div className="row-actions">
              <ActionForm
                action={removeAvatar}
                submitLabel="Retirer la photo"
                confirmLabel="Confirmer le retrait"
                className="inline-form discreet"
              >
                <span />
              </ActionForm>
            </div>
          )}
        </section>

        <section className="card" aria-labelledby="contact-title">
          <h2 id="contact-title">Coordonnées</h2>
          <p className="muted">
            L&apos;e-mail sert à la connexion et à « mot de passe oublié ». Le nom est géré par l&apos;établissement.
          </p>
          <ActionForm action={updateContact} submitLabel="Enregistrer" resetOnSuccess={false}>
            <label>
              E-mail
              <input type="email" name="email" defaultValue={me.email} maxLength={254} autoComplete="email" />
            </label>
            <label>
              Téléphone
              <input type="tel" name="phone" defaultValue={me.phone ?? ""} maxLength={30} autoComplete="tel" />
            </label>
          </ActionForm>
        </section>

        <section className="card" aria-labelledby="theme-title">
          <h2 id="theme-title">Apparence</h2>
          <p className="muted">Automatique suit le réglage clair ou sombre de votre appareil.</p>
          <ThemeToggle initial={theme} withLabels />
        </section>

        <section className="card" aria-labelledby="secu-title">
          <h2 id="secu-title">Sécurité</h2>
          <dl className="facts">
            <dt>Double authentification</dt>
            <dd>{me.totp_enabled ? "activée" : "désactivée"}</dd>
          </dl>
          <p style={{ marginTop: "0.75rem" }}>
            <Link className="button secondary" href="/securite">
              <ShieldCheck size={16} aria-hidden="true" /> Mot de passe, 2FA et appareils
            </Link>
          </p>
        </section>
      </div>
    </>
  );
}
