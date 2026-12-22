from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from audit.models import AuditLog
from notifications.models import Notification

from . import test_assignments
from .models import SessionJoin, VirtualSession


class VisioTests(APITestCase):
    setUpTestData = classmethod(test_assignments.AssignmentTests.setUpTestData.__func__)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def create(self, **extra):
        data = {
            "course": self.course.id,
            "title": "Correction du contrôle",
            "starts_at": (timezone.now() + timedelta(minutes=10)).isoformat(),
            "duration_minutes": 45,
            "generate_jitsi": True,
            **extra,
        }
        return self.as_(self.prof_user).post("/api/virtual-sessions/", data, format="json")

    def test_create_with_jitsi_and_notify(self):
        r = self.create()
        self.assertEqual(r.status_code, 201, r.content)
        self.assertTrue(r.data["url"].startswith("https://meet.jit.si/EduSecure-"))
        self.assertTrue(
            Notification.objects.filter(recipient=self.eleve, title__startswith="Classe virtuelle").exists()
        )
        self.assertTrue(Notification.objects.filter(recipient=self.parent).exists())
        self.assertFalse(Notification.objects.filter(recipient=self.eleve_b).exists())

    def test_notifications_follow_session(self):
        sid = self.create().data["id"]
        mine = Notification.objects.filter(recipient=self.eleve)
        self.assertEqual(mine.count(), 1)
        url = f"/api/virtual-sessions/{sid}/"
        self.as_(self.prof_user).patch(url, {"is_visible": False}, format="json")
        self.assertEqual(mine.count(), 0)
        self.as_(self.prof_user).patch(url, {"is_visible": True}, format="json")
        self.assertEqual(mine.count(), 1)
        later = (timezone.now() + timedelta(days=1)).isoformat()
        self.as_(self.prof_user).patch(url, {"starts_at": later, "title": "Nouveau titre"}, format="json")
        self.assertEqual(list(mine.values_list("title", flat=True)), ["Classe virtuelle déplacée : Nouveau titre"])
        self.as_(self.prof_user).delete(url)
        self.assertEqual(mine.count(), 0)

    def test_link_rules(self):
        self.assertEqual(self.create(generate_jitsi=False).status_code, 400)  # pas de lien
        r = self.create(generate_jitsi=False, url="http://visio.example.org/salle")
        self.assertEqual(r.status_code, 400)  # https obligatoire
        r = self.create(generate_jitsi=False, url="https://visio.example.org/salle")
        self.assertEqual(r.status_code, 201)
        data = {"course": self.course.id, "title": "x", "starts_at": timezone.now().isoformat(), "generate_jitsi": True}
        self.assertEqual(self.as_(self.eleve).post("/api/virtual-sessions/", data, format="json").status_code, 403)

    def test_student_joins_in_window_and_attendance(self):
        sid = self.create().data["id"]
        # L'élève ne voit pas le lien dans la liste : il passe par « rejoindre », qui enregistre la présence.
        listed = self.as_(self.eleve).get(f"/api/virtual-sessions/?course={self.course.id}").data["results"][0]
        self.assertIsNone(listed["url"])
        self.assertTrue(listed["joinable"])
        r = self.as_(self.eleve).post(f"/api/virtual-sessions/{sid}/join/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["url"].startswith("https://"))
        self.as_(self.eleve).post(f"/api/virtual-sessions/{sid}/join/")
        self.assertEqual(SessionJoin.objects.count(), 1)
        self.assertEqual(AuditLog.objects.filter(details__action="connexion à la classe virtuelle").count(), 1)
        rows = self.as_(self.prof_user).get(f"/api/virtual-sessions/{sid}/attendance/").data["students"]
        self.assertEqual({r["name"]: r["joined"] for r in rows}, {"X S1": True, "X S2": False})
        self.assertEqual(self.as_(self.eleve).get(f"/api/virtual-sessions/{sid}/attendance/").status_code, 403)
        self.assertEqual(self.as_(self.parent).post(f"/api/virtual-sessions/{sid}/join/").status_code, 403)
        self.assertEqual(self.as_(self.eleve_b).post(f"/api/virtual-sessions/{sid}/join/").status_code, 404)

    def test_too_early_and_hidden(self):
        sid = self.create(starts_at=(timezone.now() + timedelta(hours=2)).isoformat()).data["id"]
        self.assertEqual(self.as_(self.eleve).post(f"/api/virtual-sessions/{sid}/join/").status_code, 400)
        self.assertEqual(self.as_(self.prof_user).post(f"/api/virtual-sessions/{sid}/join/").status_code, 200)
        VirtualSession.objects.filter(pk=sid).update(is_visible=False)
        self.assertEqual(self.as_(self.eleve).get(f"/api/virtual-sessions/{sid}/").status_code, 404)

    def test_calendar_lists_sessions(self):
        self.create()
        start = timezone.localdate()
        r = self.as_(self.eleve).get("/api/calendar/", {"start": start, "end": start + timedelta(days=2)})
        self.assertIn("visio", [e["kind"] for e in r.data["events"]])
