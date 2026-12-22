from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from audit.models import AuditAction, AuditLog

from .models import Role, User

PASSWORD = "Mot-de-passe-solide-2026"


def make_user(username, role, **extra):
    return User.objects.create_user(username=username, password=PASSWORD, role=role, **extra)


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = make_user("prof1", Role.TEACHER, first_name="Awa", last_name="Diallo")

    def login(self, username="prof1", password=PASSWORD):
        return self.client.post("/api/auth/login/", {"username": username, "password": password})

    def test_password_is_hashed_with_argon2(self):
        self.assertTrue(self.user.password.startswith("argon2"))

    def test_login_returns_tokens_and_is_audited(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertIn("access", response.data)
        self.assertIn("refresh", response.data)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.LOGIN, username="prof1").exists())

    def test_wrong_password_is_rejected_and_audited(self):
        response = self.login(password="faux")
        self.assertEqual(response.status_code, 401)
        entry = AuditLog.objects.get(action=AuditAction.LOGIN_FAILED)
        self.assertEqual(entry.details["username"], "prof1")
        self.assertIsNone(entry.user)

    def test_inactive_user_cannot_login(self):
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.login().status_code, 401)

    @override_settings(
        REST_FRAMEWORK={
            "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
            "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
            "DEFAULT_THROTTLE_RATES": {"login": "3/min"},
        }
    )
    def test_login_is_rate_limited(self):
        from rest_framework.settings import api_settings
        from rest_framework.throttling import ScopedRateThrottle

        ScopedRateThrottle.THROTTLE_RATES = api_settings.DEFAULT_THROTTLE_RATES
        try:
            codes = [self.login(password="faux").status_code for _ in range(4)]
        finally:
            api_settings.reload()
            ScopedRateThrottle.THROTTLE_RATES = api_settings.DEFAULT_THROTTLE_RATES
        self.assertEqual(codes[-1], 429)

    def test_me_requires_authentication(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_me_returns_role(self):
        token = self.login().data["access"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        response = self.client.get("/api/auth/me/")
        self.assertEqual(response.data["role"], Role.TEACHER)
        self.assertNotIn("password", response.data)

    def test_logout_revokes_refresh_token(self):
        tokens = self.login().data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(self.client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}).status_code, 205)
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)

    def test_change_password(self):
        self.client.force_authenticate(self.user)
        bad = self.client.post("/api/auth/password/", {"current_password": "faux", "new_password": "Nouveau-mdp-2026!"})
        self.assertEqual(bad.status_code, 400)
        weak = self.client.post("/api/auth/password/", {"current_password": PASSWORD, "new_password": "123"})
        self.assertEqual(weak.status_code, 400)
        ok = self.client.post(
            "/api/auth/password/", {"current_password": PASSWORD, "new_password": "Nouveau-mdp-2026!"}
        )
        self.assertEqual(ok.status_code, 200)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Nouveau-mdp-2026!"))


class UserManagementTests(APITestCase):
    def setUp(self):
        self.admin = make_user("admin", Role.ADMIN)
        self.direction = make_user("dir", Role.DIRECTION)
        self.teacher = make_user("prof", Role.TEACHER)

    def test_teacher_cannot_list_users(self):
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.get("/api/users/").status_code, 403)

    def test_direction_creates_user_with_strong_password(self):
        self.client.force_authenticate(self.direction)
        weak = self.client.post("/api/users/", {"username": "p2", "role": Role.PARENT, "password": "azerty"})
        self.assertEqual(weak.status_code, 400)
        ok = self.client.post("/api/users/", {"username": "p2", "role": Role.PARENT, "password": PASSWORD})
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertNotIn("password", ok.data)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.CREATE, target_repr="p2").exists())

    def test_direction_cannot_create_or_see_admins(self):
        self.client.force_authenticate(self.direction)
        response = self.client.post("/api/users/", {"username": "x", "role": Role.ADMIN, "password": PASSWORD})
        self.assertEqual(response.status_code, 400)
        usernames = [u["username"] for u in self.client.get("/api/users/").data["results"]]
        self.assertNotIn("admin", usernames)

    def test_admin_can_create_admin(self):
        self.client.force_authenticate(self.admin)
        response = self.client.post("/api/users/", {"username": "a2", "role": Role.ADMIN, "password": PASSWORD})
        self.assertEqual(response.status_code, 201)

    def test_delete_deactivates_instead(self):
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.delete(f"/api/users/{self.teacher.pk}/").status_code, 204)
        self.teacher.refresh_from_db()
        self.assertFalse(self.teacher.is_active)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.DEACTIVATE).exists())

    def test_reactivate_user(self):
        self.client.force_authenticate(self.admin)
        self.client.delete(f"/api/users/{self.teacher.pk}/")
        response = self.client.patch(f"/api/users/{self.teacher.pk}/", {"is_active": True})
        self.assertEqual(response.status_code, 200)
        self.teacher.refresh_from_db()
        self.assertTrue(self.teacher.is_active)

    def test_password_change_is_audited_without_value(self):
        self.client.force_authenticate(self.admin)
        self.client.patch(f"/api/users/{self.teacher.pk}/", {"password": "Autre-mot-de-passe-99"})
        entry = AuditLog.objects.get(action=AuditAction.UPDATE)
        self.assertEqual(entry.details["changements"]["password"], "modifié")
        self.assertNotIn("Autre-mot-de-passe-99", str(entry.details))
