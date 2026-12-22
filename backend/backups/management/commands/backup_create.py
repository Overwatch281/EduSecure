from django.core.management.base import BaseCommand, CommandError

from audit.models import AuditAction
from audit.services import log_action
from backups.services import BackupError, create_backup


class Command(BaseCommand):
    help = "Crée une sauvegarde chiffrée de la base et des fichiers déposés."

    def handle(self, *args, **options):
        try:
            info = create_backup()
            log_action(
                None, AuditAction.BACKUP_CREATED, details={"fichier": info.name, "origine": "commande"}, user=None
            )
        except BackupError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde créée : {info.name} ({info.size} octets)"))
