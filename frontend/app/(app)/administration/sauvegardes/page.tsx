import { notFound } from "next/navigation";

import { ActionForm } from "@/components/ActionForm";
import { apiGet, getMe } from "@/lib/api";

import { createBackup } from "./actions";

type Backup = { name: string; size: number; created_at: string };

function formatSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} Ko` : `${(bytes / 1024 / 1024).toFixed(1)} Mo`;
}

export default async function BackupsPage({ searchParams }: { searchParams: Promise<{ erreur?: string }> }) {
  const { erreur } = await searchParams;
  const me = await getMe();
  if (me.role !== "ADMIN") notFound();
  const backups = await apiGet<Backup[]>("backups/");

  return (
    <>
      <h1>Sauvegardes</h1>
      {erreur && (
        <p className="error" role="alert">
          Cette sauvegarde n&apos;existe plus.
        </p>
      )}
      <p className="muted">
        Chaque sauvegarde contient toute la base (comptes, élèves, notes, journal…) et les documents déposés. Elle est
        chiffrée : sans la clé BACKUP_ENCRYPTION_KEY, elle est illisible. Gardez la clé à part, hors du serveur. Les
        plus anciennes sont supprimées automatiquement au-delà du nombre prévu.
      </p>
      <ActionForm action={createBackup} submitLabel="Créer une sauvegarde maintenant">
        <span />
      </ActionForm>

      <h2>Sauvegardes disponibles</h2>
      {backups.length === 0 ? (
        <p className="muted">Aucune sauvegarde pour l&apos;instant.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Date</th>
                <th>Fichier</th>
                <th>Taille</th>
              </tr>
            </thead>
            <tbody>
              {backups.map((b) => (
                <tr key={b.name}>
                  <td>{new Date(b.created_at).toLocaleString("fr-FR")}</td>
                  <td>
                    <a href={`/api/backups/${b.name}/download`}>{b.name}</a>
                  </td>
                  <td>{formatSize(b.size)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <h2>Restaurer</h2>
      <p>
        La restauration remplace toutes les données actuelles. Pour éviter une erreur de manipulation, elle se fait
        uniquement sur le serveur, en ligne de commande. L&apos;état actuel est sauvegardé juste avant :
      </p>
      <pre>
        python manage.py backup_verify chemin/vers/edusecure-AAAAMMJJ-HHMMSS.esbk{"\n"}python manage.py backup_restore
        chemin/vers/edusecure-AAAAMMJJ-HHMMSS.esbk
      </pre>
    </>
  );
}
