import shutil
import tempfile
from datetime import date
from io import StringIO
from pathlib import Path

from cryptography.fernet import Fernet
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TransactionTestCase, override_settings
from rest_framework.test import APIClient

from academics.models import Absence
from accounts.models import Role, User
from audit.models import AuditAction, AuditLog
from audit.services import log_action
from notifications.models import Notification
from school.models import SchoolClass, SchoolYear, Student

from .services import BackupError, backup_path, create_backup, list_backups, restore_backup, verify_backup

KEY = Fernet.generate_key().decode()


class BackupTests(TransactionTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.media = self.tmp / "media"
        (self.media / "documents").mkdir(parents=True)
        (self.media / "documents" / "certificat.pdf").write_bytes(b"%PDF-1.4 contenu")
        self.override = override_settings(
            BACKUP_DIR=str(self.tmp / "backups"), MEDIA_ROOT=str(self.media), BACKUP_ENCRYPTION_KEY=KEY, BACKUP_KEEP=3
        )
        self.override.enable()
        self.admin = User.objects.create_user("admin1", password="x", role=Role.ADMIN)
        self.direction = User.objects.create_user("dir1", password="x", role=Role.DIRECTION)
        year = SchoolYear.objects.create(label="2026", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        self.cls = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        alice = Student.objects.create(
            registration_number="S1",
            first_name="Alice",
            last_name="Kone",
            birth_date=date(2014, 1, 1),
            sex="F",
            school_class=self.cls,
        )
        parent = User.objects.create_user("parent1", password="x", role=Role.PARENT)
        alice.parents.add(parent)
        Absence.objects.create(student=alice, date=date(2026, 10, 1))  # crée une notification

    def tearDown(self):
        self.override.disable()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_backup_is_encrypted_and_verifiable(self):
        info = create_backup()
        raw = backup_path(info.name).read_bytes()
        self.assertNotIn(b"Alice", raw)
        self.assertNotIn(b"%PDF", raw)
        summary = verify_backup(backup_path(info.name))
        self.assertEqual(summary["media_files"], 1)
        self.assertEqual(summary["objects"]["school.student"], 1)

    def test_wrong_key_or_tampering_is_refused(self):
        path = backup_path(create_backup().name)
        with override_settings(BACKUP_ENCRYPTION_KEY=Fernet.generate_key().decode()):
            with self.assertRaisesMessage(BackupError, "Clé incorrecte"):
                verify_backup(path)
        data = bytearray(path.read_bytes())
        data[100] ^= 1
        path.write_bytes(bytes(data))
        with self.assertRaises(BackupError):
            verify_backup(path)

    def test_restore_replaces_data_and_files(self):
        path = backup_path(create_backup().name)
        Absence.objects.all().delete()
        Student.objects.all().delete()
        Student.objects.create(
            registration_number="S9", first_name="Intrus", last_name="X", birth_date=date(2014, 1, 1), sex="M"
        )
        (self.media / "documents" / "certificat.pdf").unlink()
        (self.media / "nouveau.txt").write_text("à supprimer")

        notifications_before = Notification.objects.count()
        restore_backup(path)
        self.assertEqual(list(Student.objects.values_list("first_name", flat=True)), ["Alice"])
        # Restaurer ne doit pas renvoyer de notifications (signaux ignorés au chargement).
        self.assertEqual(Notification.objects.count(), notifications_before)
        self.assertTrue((self.media / "documents" / "certificat.pdf").exists())
        self.assertFalse((self.media / "nouveau.txt").exists())
        self.assertTrue(User.objects.get(username="admin1").check_password("x"))
        # Les séquences sont recalées : on peut créer de nouveaux objets.
        Student.objects.create(
            registration_number="S2", first_name="Bob", last_name="T", birth_date=date(2014, 1, 1), sex="M"
        )

    def test_retention_keeps_latest(self):
        from unittest import mock

        names = []
        for i in range(5):
            with mock.patch("backups.services.timezone.localtime") as lt:
                lt.return_value.strftime.return_value = f"20261219-10000{i}"
                names.append(create_backup().name)
        self.assertEqual([b.name for b in list_backups()], names[:1:-1])

    def test_path_traversal_is_refused(self):
        for name in ["../settings.py", "edusecure-20261219-100000.esbk/../../x", "autre.esbk"]:
            with self.assertRaises(BackupError):
                backup_path(name)

    def test_commands(self):
        out = StringIO()
        call_command("backup_create", stdout=out)
        name = list_backups()[0].name
        call_command("backup_verify", str(backup_path(name)), stdout=out)
        self.assertIn("Sauvegarde valide", out.getvalue())
        with self.assertRaises(CommandError):
            call_command("backup_verify", str(self.tmp / "absent.esbk"))
        log_action(None, AuditAction.LOGIN_FAILED, details={"username": "apres-sauvegarde"}, user=None)
        call_command("backup_restore", str(backup_path(name)), "--oui", stdout=out)
        restored = AuditLog.objects.get(action=AuditAction.BACKUP_RESTORED)
        self.assertEqual(restored.details["fichier"], name)
        # Les traces postérieures à la sauvegarde ne sont pas effacées par la restauration.
        self.assertTrue(AuditLog.objects.filter(details__username="apres-sauvegarde").exists())
        self.assertTrue(AuditLog.objects.filter(details__motif="avant restauration").exists())
        # L'état d'avant la restauration a été sauvegardé.
        self.assertEqual(len(list_backups()), 2)

    @override_settings(DEBUG=False, BACKUP_ENCRYPTION_KEY="")
    def test_key_required_in_production(self):
        with self.assertRaisesMessage(BackupError, "BACKUP_ENCRYPTION_KEY"):
            create_backup()

    def test_api_admin_only(self):
        client = APIClient()
        client.force_authenticate(self.direction)
        self.assertEqual(client.get("/api/backups/").status_code, 403)
        client.force_authenticate(self.admin)
        created = client.post("/api/backups/")
        self.assertEqual(created.status_code, 201)
        listing = client.get("/api/backups/").data
        self.assertEqual(listing[0]["name"], created.data["name"])
        response = client.get(f"/api/backups/{created.data['name']}/download/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(b"".join(response.streaming_content).startswith(b"EDUSECURE-BACKUP-1"))
        self.assertEqual(client.get("/api/backups/inconnu.esbk/download/").status_code, 404)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.BACKUP_CREATED).exists())
