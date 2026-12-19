import re
import time
from datetime import date
from unittest import mock

import pyotp
from django.core import mail
from django.core.cache import cache
from django.test import override_settings
from rest_framework.test import APITestCase

from audit.models import AuditAction, AuditLog
from notifications.models import Notification
from school.models import SchoolClass, SchoolYear, Student, Teacher

from . import security
from .models import Role, User

PASSWORD = "Mot-de-passe-solide-2026"


class SecurityTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = User.objects.create_user("prof1", email="prof1@ecole.test", password=PASSWORD, role=Role.TEACHER)
        Teacher.objects.create(user=cls.user, staff_number="ENS-01")
        cls.student_user = User.objects.create_user("eleve1", password=PASSWORD, role=Role.STUDENT)
        year = SchoolYear.objects.create(label="2026", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        cls_ = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        Student.objects.create(
            registration_number="MAT-2026-001",
            first_name="A",
            last_name="B",
            birth_date=date(2014, 1, 1),
            sex="F",
            school_class=cls_,
            user=cls.student_user,
        )
        cls.direction = User.objects.create_user("dir", password=PASSWORD, role=Role.DIRECTION)

    def setUp(self):
        cache.clear()  # compteurs de limitation de débit

    def login(self, username="prof1", password=PASSWORD, **extra):
        return self.client.post("/api/auth/login/", {"username": username, "password": password, **extra})

    def test_login_with_email_or_registration_number(self):
        self.assertEqual(self.login("PROF1@ecole.test").status_code, 200)
        self.assertEqual(self.login("ENS-01").status_code, 200)
        self.assertEqual(self.login("mat-2026-001").status_code, 200)
        self.assertEqual(self.login("inconnu").status_code, 401)

    @override_settings(LOCKOUT_THRESHOLD=3, LOCKOUT_MINUTES=15)
    def test_lockout_after_failures_and_unlock(self):
        for _ in range(2):
            self.assertEqual(self.login(password="faux").status_code, 401)
        third = self.login(password="faux")
        self.assertTrue(third.data["locked"])  # annoncé dès la tentative qui verrouille
        response = self.login()  # bon mot de passe, mais compte verrouillé
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.data["locked"])
        self.assertTrue(
            AuditLog.objects.filter(action=AuditAction.ACCOUNT_LOCKED, target_id=str(self.user.pk)).exists()
        )
        self.assertTrue(
            Notification.objects.filter(recipient=self.user, title__startswith="Compte verrouillé").exists()
        )

        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.post(f"/api/users/{self.user.pk}/unlock/").status_code, 200)
        self.client.force_authenticate(None)
        self.assertEqual(self.login().status_code, 200)

    @override_settings(LOCKOUT_THRESHOLD=3)
    def test_success_resets_failure_counter(self):
        self.login(password="faux")
        self.login(password="faux")
        self.assertEqual(self.login().status_code, 200)
        self.login(password="faux")
        self.assertEqual(self.login().status_code, 200)

    def enable_2fa(self):
        self.client.force_authenticate(self.user)
        setup = self.client.post("/api/auth/2fa/setup/").data
        self.assertTrue(setup["qr_svg"].startswith("data:image/svg+xml"))
        totp = pyotp.TOTP(setup["secret"])
        self.assertEqual(self.client.post("/api/auth/2fa/enable/", {"code": "000000"}).status_code, 400)
        self.assertEqual(self.client.post("/api/auth/2fa/enable/", {"code": totp.now()}).status_code, 200)
        self.client.force_authenticate(None)
        return totp

    def test_two_factor_login(self):
        totp = self.enable_2fa()
        response = self.login()
        self.assertEqual(response.status_code, 401)
        self.assertTrue(response.data["otp_required"])
        self.assertNotIn("access", response.data)
        self.assertEqual(self.login(otp="123456").status_code, 401)
        # Le code utilisé à l'activation ne peut pas resservir : on prend le pas suivant.
        later = time.time() + 30
        with mock.patch("accounts.security.time.time", return_value=later):
            code = totp.at(later)
            self.assertEqual(self.login(otp=code).status_code, 200)
            self.assertEqual(self.login(otp=code).status_code, 401)  # rejeu refusé

    def test_secret_is_encrypted_at_rest(self):
        self.client.force_authenticate(self.user)
        secret = self.client.post("/api/auth/2fa/setup/").data["secret"]
        self.user.refresh_from_db()
        self.assertNotIn(secret, self.user.totp_secret)
        self.assertEqual(security.decrypt(self.user.totp_secret), secret)

    def test_disable_2fa_needs_password_and_code_and_admin_reset(self):
        totp = self.enable_2fa()
        self.client.force_authenticate(self.user)
        later = time.time() + 30
        with mock.patch("accounts.security.time.time", return_value=later):
            r = self.client.post("/api/auth/2fa/disable/", {"code": totp.at(later), "password": "faux"})
            self.assertEqual(r.status_code, 400)
        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.post(f"/api/users/{self.user.pk}/reset-2fa/").status_code, 200)
        self.client.force_authenticate(None)
        self.assertEqual(self.login().status_code, 200)

    def test_password_reset_flow(self):
        r = self.client.post("/api/auth/password-reset/", {"email": "inconnu@ecole.test"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 0)
        tokens = self.login().data
        r = self.client.post("/api/auth/password-reset/", {"email": "prof1@ecole.test"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        uid, token = re.search(r"uid=([\w-]+)&token=([\w-]+)", mail.outbox[0].body).groups()

        confirm = "/api/auth/password-reset/confirm/"
        weak = self.client.post(confirm, {"uid": uid, "token": token, "new_password": "123"})
        self.assertEqual(weak.status_code, 400)
        new = "Nouveau-mot-de-passe-2027"
        r = self.client.post(confirm, {"uid": uid, "token": token, "new_password": new})
        self.assertEqual(r.status_code, 200)
        # Lien à usage unique, anciennes sessions révoquées.
        again = self.client.post(
            "/api/auth/password-reset/confirm/", {"uid": uid, "token": token, "new_password": new + "x"}
        )
        self.assertEqual(again.status_code, 400)
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)
        self.assertEqual(self.login(password=new).status_code, 200)

    def test_logout_all_revokes_access_and_refresh(self):
        first = self.login().data
        time.sleep(1.1)  # les dates des jetons sont à la seconde
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {first['access']}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)
        self.assertEqual(self.client.post("/api/auth/logout-all/").status_code, 200)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        self.client.credentials()
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": first["refresh"]}).status_code, 401)
        time.sleep(1.1)
        fresh = self.login().data
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {fresh['access']}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_history_and_unusual_login_alert(self):
        self.client.post("/api/auth/login/", {"username": "prof1", "password": PASSWORD}, REMOTE_ADDR="10.0.0.1")
        self.client.post("/api/auth/login/", {"username": "prof1", "password": PASSWORD}, REMOTE_ADDR="10.0.0.1")
        self.assertFalse(
            Notification.objects.filter(recipient=self.user, title__startswith="Nouvelle connexion").exists()
        )
        self.client.post("/api/auth/login/", {"username": "prof1", "password": "faux"}, REMOTE_ADDR="10.0.0.9")
        self.client.post("/api/auth/login/", {"username": "prof1", "password": PASSWORD}, REMOTE_ADDR="10.0.0.9")
        self.assertTrue(
            Notification.objects.filter(recipient=self.user, title__startswith="Nouvelle connexion").exists()
        )

        self.client.force_authenticate(self.user)
        history = self.client.get("/api/auth/login-history/").data
        self.assertEqual([h["action"] for h in history], ["LOGIN", "LOGIN_FAILED", "LOGIN", "LOGIN"])
        # Un autre compte ne voit pas cet historique.
        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.get("/api/auth/login-history/").data, [])

    def test_deactivation_revokes_sessions(self):
        tokens = self.login().data
        self.client.force_authenticate(self.direction)
        self.client.delete(f"/api/users/{self.user.pk}/")
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)

    def test_patch_deactivation_is_logged_as_deactivation(self):
        tokens = self.login().data
        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.patch(f"/api/users/{self.user.pk}/", {"is_active": False}).status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.DEACTIVATE, target_id=str(self.user.pk)).exists())
        self.client.force_authenticate(None)
        self.assertEqual(self.client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}).status_code, 401)

    def test_admin_actions_have_specific_audit_entries(self):
        self.client.force_authenticate(self.direction)
        url = f"/api/users/{self.user.pk}/"
        self.client.patch(url, {"is_active": False})
        self.client.patch(url, {"is_active": True})
        self.client.patch(url, {"password": "Encore-Un-Nouveau-2027"})
        actions = list(
            AuditLog.objects.filter(target_id=str(self.user.pk), target_type="accounts.User")
            .order_by("id")
            .values_list("action", flat=True)
        )
        self.assertEqual(actions[-3:], ["DEACTIVATE", "REACTIVATE", "PASSWORD_CHANGE"])

    def test_refused_reset_link_is_logged(self):
        from django.utils.encoding import force_bytes
        from django.utils.http import urlsafe_base64_encode

        uid = urlsafe_base64_encode(force_bytes(self.user.pk))
        r = self.client.post("/api/auth/password-reset/confirm/", {"uid": uid, "token": "faux", "new_password": "x"})
        self.assertEqual(r.status_code, 400)
        entry = AuditLog.objects.get(action=AuditAction.PASSWORD_RESET)
        self.assertEqual(entry.details["etape"], "lien refusé")
