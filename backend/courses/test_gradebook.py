from datetime import date, timedelta
from decimal import Decimal

from django.utils import timezone
from rest_framework.test import APITestCase

from academics.models import Evaluation
from audit.models import AuditAction, AuditLog
from school.models import Student

from . import test_assignments
from .models import Assignment, Attempt, Quiz, Submission


class Base(APITestCase):
    setUpTestData = classmethod(test_assignments.AssignmentTests.setUpTestData.__func__)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def setUp(self):
        now = timezone.now()
        self.devoir = Assignment.objects.create(
            section=self.section, title="=HYPERLINK(1)", instructions="x", due_at=now + timedelta(days=2), max_score=10
        )
        self.quiz = Quiz.objects.create(
            section=self.section, title="Quiz 1", is_visible=True, closes_at=now + timedelta(days=3), max_score=20
        )
        Submission.objects.create(assignment=self.devoir, student=self.alice, text="r", submitted_at=now, score=7)
        Submission.objects.create(assignment=self.devoir, student=self.carl, text="r", submitted_at=now)
        for score in ("12", "16"):
            Attempt.objects.create(quiz=self.quiz, student=self.alice, started_at=now, submitted_at=now, score=score)


class GradebookTests(Base):
    def test_gradebook_json(self):
        data = self.as_(self.prof_user).get(f"/api/courses/{self.course.id}/gradebook/").data
        self.assertEqual([c["key"] for c in data["columns"]], [f"devoir-{self.devoir.id}", f"quiz-{self.quiz.id}"])
        alice = next(r for r in data["rows"] if r["student"] == self.alice.id)
        carl = next(r for r in data["rows"] if r["student"] == self.carl.id)
        self.assertEqual([c["score"] for c in alice["cells"]], [Decimal("7"), Decimal("16")])
        self.assertEqual(alice["average"], Decimal("15.00"))  # (14 + 16) / 2 sur 20
        self.assertEqual([c["status"] for c in carl["cells"]], ["à corriger", "non fait"])
        self.assertIsNone(carl["average"])

    def test_average_uses_report_card_coefficients(self):
        ev = Evaluation.objects.create(
            school_class=self.course.school_class,
            subject=self.course.subject,
            title="Quiz 1",
            date=date.today(),
            term=1,
            coefficient=3,
        )
        Quiz.objects.filter(pk=self.quiz.pk).update(evaluation=ev)
        data = self.as_(self.prof_user).get(f"/api/courses/{self.course.id}/gradebook/").data
        alice = next(r for r in data["rows"] if r["student"] == self.alice.id)
        self.assertEqual(alice["average"], Decimal("15.50"))  # (14 × 1 + 16 × 3) / 4

    def test_gradebook_reserved_to_team(self):
        for user in (self.eleve, self.parent):
            self.assertEqual(self.as_(user).get(f"/api/courses/{self.course.id}/gradebook/").status_code, 403)
        self.assertEqual(self.as_(self.direction).get(f"/api/courses/{self.course.id}/gradebook/").status_code, 200)

    def test_csv_export_is_logged_and_safe(self):
        r = self.as_(self.prof_user).get(f"/api/courses/{self.course.id}/gradebook/", {"export": "csv"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("attachment", r["Content-Disposition"])
        text = r.content.decode("utf-8-sig")
        header, *lines = text.strip().splitlines()
        self.assertTrue(header.startswith("Élève;'=HYPERLINK(1) (devoir, /10)"))
        self.assertIn("X S1;7;16;15;", lines[0])
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.DOWNLOAD, target_type="courses.Course").exists())


class CalendarTests(Base):
    def test_student_calendar(self):
        Evaluation.objects.create(
            school_class=self.course.school_class,
            subject=self.course.subject,
            title="Contrôle",
            date=timezone.localdate() + timedelta(days=1),
            term=1,
        )
        start = timezone.localdate()
        r = self.as_(self.eleve).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        self.assertEqual(r.status_code, 200, r.content)
        kinds = {(e["kind"], e["title"], e["done"]) for e in r.data["events"]}
        self.assertIn(("devoir", "=HYPERLINK(1)", True), kinds)
        self.assertIn(("quiz", "Quiz 1", True), kinds)
        self.assertIn(("evaluation", "Contrôle", None), kinds)
        # Carl a rendu le devoir mais pas fait le quiz.
        r = self.as_(self.eleve2).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        done = {e["kind"]: e["done"] for e in r.data["events"]}
        self.assertEqual((done["devoir"], done["quiz"]), (True, False))

    def test_hidden_and_other_class_excluded(self):
        Quiz.objects.filter(pk=self.quiz.pk).update(is_visible=False)
        start = timezone.localdate()
        r = self.as_(self.eleve).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        self.assertNotIn("quiz", {e["kind"] for e in r.data["events"]})
        r = self.as_(self.eleve_b).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        self.assertEqual(r.data["events"], [])
        # Le parent voit les échéances de son enfant.
        r = self.as_(self.parent).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        self.assertEqual([e["kind"] for e in r.data["events"]], ["devoir"])
        # L'enseignant voit le quiz masqué, signalé comme tel.
        r = self.as_(self.prof_user).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        hidden = {e["kind"]: e["hidden"] for e in r.data["events"]}
        self.assertEqual((hidden["quiz"], hidden["devoir"]), (True, False))

    def test_missed_deadline_and_child_name_for_parent(self):
        Assignment.objects.filter(pk=self.devoir.pk).update(
            due_at=timezone.now() - timedelta(hours=1), allow_late=False
        )
        start = timezone.localdate() - timedelta(days=1)
        r = self.as_(self.parent).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        ev = next(e for e in r.data["events"] if e["kind"] == "devoir")
        self.assertEqual((ev["done"], ev["who"]), (True, "S1"))
        r = self.as_(self.eleve2).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        ev = next(e for e in r.data["events"] if e["kind"] == "devoir")
        self.assertEqual((ev["done"], ev["missed"], ev["who"]), (True, False, ""))
        Submission.objects.filter(student=self.carl).delete()
        r = self.as_(self.eleve2).get("/api/calendar/", {"start": start, "end": start + timedelta(days=10)})
        ev = next(e for e in r.data["events"] if e["kind"] == "devoir")
        self.assertEqual((ev["done"], ev["missed"]), (False, True))

    def test_bad_range(self):
        r = self.as_(self.eleve).get("/api/calendar/", {"start": "2026-01-01", "end": "2026-12-31"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.as_(self.eleve).get("/api/calendar/", {"start": "demain"}).status_code, 400)
        self.assertEqual(Student.objects.count(), 3)
