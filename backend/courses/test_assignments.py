from datetime import date, timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from academics.models import Evaluation, Grade, Subject
from accounts.models import Role, User
from audit.models import AuditAction, AuditLog
from notifications.models import Notification
from school.models import SchoolClass, SchoolYear, Student, Teacher

from .models import Assignment, Course, Section, Submission
from .tests import MEDIA, PDF


@override_settings(MEDIA_ROOT=MEDIA, COURSE_FILE_MAX_SIZE=64 * 1024)
class AssignmentTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        def mk(name, role):
            return User.objects.create_user(name, password="x", role=role)

        cls.direction = mk("dir", Role.DIRECTION)
        cls.prof_user = mk("prof", Role.TEACHER)
        cls.prof2_user = mk("prof2", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        cls.eleve = mk("eleve", Role.STUDENT)
        cls.eleve2 = mk("eleve2", Role.STUDENT)
        cls.eleve_b = mk("eleveb", Role.STUDENT)
        year = SchoolYear.objects.create(label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        cls.prof = Teacher.objects.create(user=cls.prof_user, staff_number="E1")
        prof2 = Teacher.objects.create(user=cls.prof2_user, staff_number="E2")
        class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        class_b = SchoolClass.objects.create(name="6e B", level="6e", school_year=year)
        class_a.teachers.add(cls.prof, prof2)
        maths = Subject.objects.create(name="Mathématiques", code="MATH")

        def student(n, user, klass):
            return Student.objects.create(
                registration_number=n,
                first_name=n,
                last_name="X",
                birth_date=date(2014, 1, 1),
                sex="F",
                school_class=klass,
                user=user,
            )

        cls.alice = student("S1", cls.eleve, class_a)
        cls.alice.parents.add(cls.parent)
        cls.carl = student("S2", cls.eleve2, class_a)
        student("S3", cls.eleve_b, class_b)
        cls.course = Course.objects.create(
            school_class=class_a, subject=maths, teacher=cls.prof, title="Maths", is_published=True
        )
        cls.section = Section.objects.create(course=cls.course, title="Ch 1", position=1)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def create_assignment(self, **extra):
        data = {
            "section": self.section.id,
            "title": "Exercices p. 12",
            "instructions": "Faire les exercices 1 à 5.",
            "due_at": (timezone.now() + timedelta(days=3)).isoformat(),
            "max_score": "20",
            **extra,
        }
        r = self.as_(self.prof_user).post("/api/assignments/", data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        return Assignment.objects.get(pk=r.data["id"])

    def submit(self, user, assignment, **data):
        payload = {"assignment": assignment.id, **data}
        return self.as_(user).post("/api/submissions/", payload, format="multipart")

    def test_create_notifies_and_links_evaluation(self):
        a = self.create_assignment(counts_in_grades=True, term=1, coefficient="2")
        self.assertIsNotNone(a.evaluation)
        ev = a.evaluation
        self.assertEqual(
            (ev.term, ev.coefficient, ev.school_class, ev.teacher), (1, 2, self.course.school_class, self.prof)
        )
        self.assertTrue(Notification.objects.filter(recipient=self.eleve, title__startswith="Nouveau devoir").exists())
        self.assertFalse(Notification.objects.filter(recipient=self.eleve_b).exists())
        info = self.as_(self.prof_user).get(f"/api/assignments/{a.pk}/").data["in_grades"]
        self.assertEqual(info, {"term": "1er trimestre", "coefficient": "2"})

    def test_counts_in_grades_requires_term(self):
        r = self.as_(self.prof_user).post(
            "/api/assignments/",
            {
                "section": self.section.id,
                "title": "X",
                "instructions": "Y",
                "due_at": timezone.now().isoformat(),
                "counts_in_grades": True,
            },
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_only_responsible_teacher_creates(self):
        r = self.as_(self.prof2_user).post(
            "/api/assignments/",
            {"section": self.section.id, "title": "X", "instructions": "Y", "due_at": timezone.now().isoformat()},
            format="json",
        )
        self.assertEqual(r.status_code, 403)

    def test_student_submits_text_and_file_then_replaces(self):
        a = self.create_assignment()
        r = self.submit(self.eleve, a, text="Ma réponse", file=SimpleUploadedFile("copie.pdf", PDF))
        self.assertEqual(r.status_code, 201, r.content)
        sub = Submission.objects.get()
        first_file = sub.file.name
        self.assertTrue(sub.file.storage.exists(first_file))
        # Nouveau texte sans fichier : l'ancien fichier est gardé…
        r = self.submit(self.eleve, a, text="Version corrigée")
        self.assertEqual(r.status_code, 201)
        sub.refresh_from_db()
        self.assertEqual((sub.text, sub.file.name), ("Version corrigée", first_file))
        # … sauf si l'élève demande à le retirer.
        r = self.submit(self.eleve, a, text="Sans fichier", remove_file="true")
        sub.refresh_from_db()
        self.assertFalse(sub.file)
        self.assertFalse(sub.file.storage.exists(first_file))
        self.assertEqual(Submission.objects.count(), 1)
        updates = AuditLog.objects.filter(action=AuditAction.UPDATE, target_type="courses.Submission").order_by("id")
        self.assertEqual([u.details.get("action") for u in updates], ["texte modifié", "fichier retiré, texte modifié"])

    def test_empty_submission_refused(self):
        a = self.create_assignment()
        self.assertEqual(self.submit(self.eleve, a, text=" ").status_code, 400)

    def test_teacher_and_parent_cannot_submit(self):
        a = self.create_assignment()
        self.assertEqual(self.submit(self.prof_user, a, text="x").status_code, 403)
        self.assertEqual(self.submit(self.parent, a, text="x").status_code, 403)

    def test_other_class_cannot_submit(self):
        a = self.create_assignment()
        self.assertEqual(self.submit(self.eleve_b, a, text="x").status_code, 403)

    def test_deadline(self):
        a = self.create_assignment(due_at=(timezone.now() - timedelta(hours=1)).isoformat(), allow_late=False)
        r = self.submit(self.eleve, a, text="trop tard")
        self.assertEqual(r.status_code, 400)
        a.allow_late = True
        a.save()
        r = self.submit(self.eleve, a, text="en retard")
        self.assertEqual(r.status_code, 201)
        self.assertTrue(r.data["is_late"])

    def test_grading_reports_to_gradebook_and_locks(self):
        a = self.create_assignment(counts_in_grades=True, term=2)
        self.submit(self.eleve, a, text="Réponse")
        sub = Submission.objects.get()
        r = self.as_(self.prof2_user).post(f"/api/submissions/{sub.id}/grade/", {"score": "15"}, format="json")
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.prof_user).post(f"/api/submissions/{sub.id}/grade/", {"score": "25"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.as_(self.prof_user).post(
            f"/api/submissions/{sub.id}/grade/", {"score": "15,5", "feedback": "Bon travail"}, format="json"
        )
        self.assertEqual(r.status_code, 200, r.content)
        grade = Grade.objects.get(evaluation=a.evaluation, student=self.alice)
        self.assertEqual(grade.score, 15.5)
        self.assertTrue(Notification.objects.filter(recipient=self.parent, title__startswith="Nouvelle note").exists())
        # Après correction, l'élève ne peut plus modifier son rendu.
        self.assertEqual(self.submit(self.eleve, a, text="modif").status_code, 400)
        # Le barème ne peut plus descendre sous une note déjà donnée.
        r = self.as_(self.prof_user).patch(f"/api/assignments/{a.id}/", {"max_score": "10"}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_grading_without_gradebook_notifies_family(self):
        a = self.create_assignment()
        self.submit(self.eleve, a, text="Réponse")
        sub = Submission.objects.get()
        self.as_(self.prof_user).post(f"/api/submissions/{sub.id}/grade/", {"score": "12"}, format="json")
        self.assertFalse(Evaluation.objects.exists())
        self.assertTrue(Notification.objects.filter(recipient=self.parent, title__startswith="Devoir corrigé").exists())

    def test_visibility_of_submissions(self):
        a = self.create_assignment()
        self.submit(self.eleve, a, text="Alice")
        self.submit(self.eleve2, a, text="Carl")
        self.assertEqual(self.as_(self.eleve).get("/api/submissions/").data["count"], 1)
        self.assertEqual(self.as_(self.parent).get("/api/submissions/").data["count"], 1)
        self.assertEqual(self.as_(self.prof_user).get("/api/submissions/").data["count"], 2)
        carl = Submission.objects.get(student=self.carl)
        self.assertEqual(self.as_(self.eleve).get(f"/api/submissions/{carl.id}/").status_code, 404)
        rows = self.as_(self.prof_user).get(f"/api/assignments/{a.id}/submissions/").data["students"]
        self.assertEqual([r["submission"] is not None for r in rows], [True, True])
        self.assertEqual(self.as_(self.eleve).get(f"/api/assignments/{a.id}/submissions/").status_code, 403)

    def test_download_submission(self):
        a = self.create_assignment()
        self.submit(self.eleve, a, text="x", file=SimpleUploadedFile("copie.pdf", PDF))
        sub = Submission.objects.get()
        self.assertEqual(self.as_(self.prof_user).get(f"/api/submissions/{sub.id}/download/").status_code, 200)
        self.assertEqual(self.as_(self.eleve2).get(f"/api/submissions/{sub.id}/download/").status_code, 404)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.ACCESS_DENIED, user=self.eleve2).exists())

    def test_progress_counts_submissions_and_detail_shows_my_submission(self):
        a = self.create_assignment()
        self.submit(self.eleve, a, text="x")
        data = self.as_(self.eleve).get(f"/api/courses/{self.course.id}/").data
        self.assertEqual(data["progress"], {"done": 1, "total": 1, "percent": 100})
        mine = data["sections"][0]["assignments"][0]["my_submission"]
        self.assertEqual(mine["text"], "x")
        stats = self.as_(self.prof_user).get(f"/api/courses/{self.course.id}/").data["sections"][0]["assignments"][0]
        self.assertEqual(stats["stats"], {"submitted": 1, "graded": 0, "students": 2})

    def test_hidden_assignment(self):
        a = self.create_assignment(is_visible=False)
        self.assertEqual(self.as_(self.eleve).get(f"/api/assignments/{a.id}/").status_code, 404)
        self.assertEqual(self.submit(self.eleve, a, text="x").status_code, 403)

    def test_delete_assignment_keeps_grades(self):
        a = self.create_assignment(counts_in_grades=True, term=1)
        self.submit(self.eleve, a, text="x")
        sub = Submission.objects.get()
        self.as_(self.prof_user).post(f"/api/submissions/{sub.id}/grade/", {"score": "10"}, format="json")
        ev_id = a.evaluation_id
        self.assertEqual(self.as_(self.prof_user).delete(f"/api/assignments/{a.id}/").status_code, 204)
        self.assertTrue(Grade.objects.filter(evaluation_id=ev_id).exists())
