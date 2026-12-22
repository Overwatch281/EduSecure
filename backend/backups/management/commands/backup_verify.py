from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from backups.services import BackupError, verify_backup


class Command(BaseCommand):
    help = "Vérifie qu'une sauvegarde se déchiffre et résume son contenu, sans rien modifier."

    def add_arguments(self, parser):
        parser.add_argument("fichier")

    def handle(self, *args, **options):
        try:
            summary = verify_backup(Path(options["fichier"]))
        except (BackupError, OSError) as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"Sauvegarde valide, créée le {summary['created_at']}"))
        self.stdout.write(f"Fichiers déposés : {summary['media_files']}")
        for model, count in sorted(summary["objects"].items()):
            self.stdout.write(f"  {model} : {count}")
