from django.test import TestCase, override_settings
from rest_framework.test import APITestCase

from accounts.models import Role, User

from .models import AuditAction, AuditLog, ImmutableAuditError
from .services import _client_ip


class ImmutabilityTests(TestCase):
    def test_entries_cannot_be_changed_or_deleted(self):
        entry = AuditLog.objects.create(action=AuditAction.LOGIN, username="x")
        entry.username = "y"
        with self.assertRaises(ImmutableAuditError):
            entry.save()
        with self.assertRaises(ImmutableAuditError):
            entry.delete()


class ClientIpTests(TestCase):
    class FakeRequest:
        META = {"REMOTE_ADDR": "10.0.0.1", "HTTP_X_REAL_IP": "1.2.3.4"}

    def test_header_ignored_by_default(self):
        self.assertEqual(_client_ip(self.FakeRequest()), "10.0.0.1")

    @override_settings(AUDIT_TRUST_X_REAL_IP=True)
    def test_header_used_behind_trusted_proxy(self):
        self.assertEqual(_client_ip(self.FakeRequest()), "1.2.3.4")


class AuditApiTests(APITestCase):
    def setUp(self):
        AuditLog.objects.create(action=AuditAction.LOGIN, username="someone")

    def test_only_staff_can_read(self):
        teacher = User.objects.create_user("prof", password="x", role=Role.TEACHER)
        self.client.force_authenticate(teacher)
        self.assertEqual(self.client.get("/api/audit-logs/").status_code, 403)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.ACCESS_DENIED, username="prof").exists())

        direction = User.objects.create_user("dir", password="x", role=Role.DIRECTION)
        self.client.force_authenticate(direction)
        response = self.client.get("/api/audit-logs/?action=LOGIN")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)

    def test_api_is_read_only(self):
        admin = User.objects.create_user("admin", password="x", role=Role.ADMIN)
        self.client.force_authenticate(admin)
        entry = AuditLog.objects.first()
        self.assertEqual(self.client.delete(f"/api/audit-logs/{entry.pk}/").status_code, 405)
        self.assertEqual(self.client.post("/api/audit-logs/", {"action": "LOGIN"}).status_code, 405)
