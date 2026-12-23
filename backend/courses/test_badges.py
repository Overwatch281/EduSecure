from django.utils import timezone
from rest_framework.test import APITestCase

from audit.models import AuditAction, AuditLog
from notifications.models import Notification

from . import test_assignments
from .models import Assignment, BadgeAward, Resource, Section, Submission


class BadgeTests(APITestCase):
    setUpTestData = classmethod(test_assignments.AssignmentTests.setUpTestData.__func__)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def setUp(self):
        self.page = Resource.objects.create(section=self.section, kind=Resource.Kind.PAGE, title="Leçon", body="x")
        self.devoir = Assignment.objects.create(
            section=self.section, title="D1", instructions="x", due_at=timezone.now(), max_score=20
        )

    def create(self, **extra):
        data = {"course": self.course.id, "name": "Bravo", "criterion": "COMPLETION", **extra}
        return self.as_(self.prof_user).post("/api/badges/", data, format="json")

    def test_completion_badge_awarded_automatically(self):
        r = self.create(is_certificate=True)
        self.assertEqual(r.status_code, 201, r.content)
        self.as_(self.eleve).post(f"/api/course-resources/{self.page.id}/complete/", {"done": True})
        self.assertFalse(BadgeAward.objects.exists())
        Submission.objects.create(assignment=self.devoir, student=self.alice, text="r", submitted_at=timezone.now())
        award = BadgeAward.objects.get()
        self.assertEqual(award.student, self.alice)
        self.assertTrue(Notification.objects.filter(recipient=self.parent, title__startswith="Certificat").exists())
        # Le certificat est imprimable par l'élève, vérifiable publiquement sans connexion.
        data = self.as_(self.eleve).get(f"/api/badge-awards/{award.id}/certificate/").data
        self.assertIn(str(award.code), data["verify_url"])
        self.assertTrue(data["qr_svg"].startswith("data:image/svg+xml"))
        self.client.force_authenticate(None)
        r = self.client.get(f"/api/verify/{award.code}/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["student"], "S1 X.")
        self.assertEqual(self.client.get("/api/verify/00000000-0000-0000-0000-000000000000/").status_code, 404)

    def test_average_badge_and_retroactive(self):
        Submission.objects.create(
            assignment=self.devoir, student=self.alice, text="r", submitted_at=timezone.now(), score=16
        )
        Submission.objects.create(
            assignment=self.devoir, student=self.carl, text="r", submitted_at=timezone.now(), score=9
        )
        self.assertEqual(self.create(criterion="AVERAGE").status_code, 400)  # seuil manquant
        r = self.create(name="Excellence", criterion="AVERAGE", threshold="14")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(list(BadgeAward.objects.values_list("student", flat=True)), [self.alice.id])
        log = AuditLog.objects.get(target_type="courses.BadgeAward")
        self.assertEqual((log.user, log.details["action"]), (None, "attribution automatique"))

    def test_manual_grant_and_revoke(self):
        badge_id = self.create(name="Entraide", criterion="MANUAL").data["id"]
        r = self.as_(self.eleve).post(f"/api/badges/{badge_id}/grant/", {"student": self.alice.id})
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.prof_user).post(f"/api/badges/{badge_id}/grant/", {"student": self.alice.id})
        self.assertEqual(r.status_code, 201)
        self.assertEqual(
            self.as_(self.prof_user).post(f"/api/badges/{badge_id}/grant/", {"student": self.alice.id}).status_code, 400
        )
        r = self.as_(self.prof_user).post(
            f"/api/badges/{badge_id}/grant/", {"student": self.eleve_b.student_profile.id}
        )
        self.assertEqual(r.status_code, 400)  # autre classe
        # L'élève voit le badge comme obtenu, le parent voit le prénom de l'enfant.
        b = self.as_(self.eleve).get(f"/api/badges/?course={self.course.id}").data["results"][0]
        self.assertTrue(b["earned"])
        b = self.as_(self.parent).get(f"/api/badges/?course={self.course.id}").data["results"][0]
        self.assertEqual(b["earned"], ["S1"])
        # Un badge sans certificat n'en produit pas.
        award = BadgeAward.objects.get()
        self.assertEqual(self.as_(self.eleve).get(f"/api/badge-awards/{award.id}/certificate/").status_code, 400)
        self.assertEqual(self.as_(self.eleve_b).get(f"/api/badge-awards/{award.id}/").status_code, 404)
        self.assertTrue(Notification.objects.filter(recipient=self.parent, title="Badge obtenu : Entraide").exists())
        r = self.as_(self.prof_user).post(f"/api/badges/{badge_id}/revoke/", {"student": self.alice.id})
        self.assertEqual(r.status_code, 204)
        self.assertFalse(Notification.objects.filter(title="Badge obtenu : Entraide").exists())
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.DELETE, target_type="courses.BadgeAward").exists())

    def test_hidden_section_not_required(self):
        hidden = Section.objects.create(course=self.course, title="Brouillon", position=2, is_visible=False)
        Resource.objects.create(section=hidden, kind=Resource.Kind.PAGE, title="Pas encore", body="x")
        self.create()
        self.as_(self.eleve).post(f"/api/course-resources/{self.page.id}/complete/", {"done": True})
        Submission.objects.create(assignment=self.devoir, student=self.alice, text="r", submitted_at=timezone.now())
        self.assertEqual(BadgeAward.objects.count(), 1)
