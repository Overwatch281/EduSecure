from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from audit.models import AuditAction
from audit.services import log_action
from backups.services import BackupError, create_backup, restore_backup


class Command(BaseCommand):
    help = "Restaure une sauvegarde : REMPLACE toute la base et les fichiers déposés."

    def add_arguments(self, parser):
        parser.add_argument("fichier")
        parser.add_argument("--oui", action="store_true", help="Ne pas demander de confirmation.")
        parser.add_argument(
            "--sans-sauvegarde-avant", action="store_true", help="Ne pas sauvegarder l'état actuel avant de restaurer."
        )

    def handle(self, *args, **options):
        path = Path(options["fichier"])
        if not options["oui"]:
            answer = input(
                f"Toutes les données actuelles seront remplacées par {path.name}. Tapez RESTAURER pour continuer : "
            )
            if answer.strip() != "RESTAURER":
                raise CommandError("Restauration annulée.")
        try:
            before = None
            if not options["sans_sauvegarde_avant"]:
                # Sans rétention : elle pourrait supprimer le fichier qu'on s'apprête à restaurer.
                before = create_backup(retention=False)
                log_action(
                    None,
                    AuditAction.BACKUP_CREATED,
                    details={"fichier": before.name, "origine": "commande", "motif": "avant restauration"},
                    user=None,
                )
                self.stdout.write(f"État actuel sauvegardé dans {before.name}")
            manifest = restore_backup(path)
            details = {"fichier": path.name, "origine": "commande", "sauvegarde_du": manifest.get("created_at")}
            if before:
                details["etat_precedent"] = before.name
            log_action(None, AuditAction.BACKUP_RESTORED, details=details, user=None)
        except (BackupError, OSError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Restauration terminée (sauvegarde du {manifest['created_at']})."))
