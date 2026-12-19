from datetime import date
from decimal import Decimal

from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditAction, AuditLog
from school.models import Enrollment, SchoolClass, SchoolYear, Student, Teacher

from .models import Absence, Evaluation, Grade, Subject


class AcademicsTestBase(APITestCase):
    @classmethod
    def setUpTestData(cls):
        def mk(name, role):
            return User.objects.create_user(name, password="x", role=role)

        cls.direction = mk("dir", Role.DIRECTION)
        cls.prof_user = mk("prof", Role.TEACHER)
        cls.prof2_user = mk("prof2", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        cls.eleve_user = mk("eleve", Role.STUDENT)

        cls.year = SchoolYear.objects.create(
            label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1), is_current=True
        )
        cls.prof = Teacher.objects.create(user=cls.prof_user, staff_number="E1")
        cls.prof2 = Teacher.objects.create(user=cls.prof2_user, staff_number="E2")
        cls.class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=cls.year, capacity=1)
        cls.class_a.teachers.add(cls.prof)
        cls.class_b = SchoolClass.objects.create(name="6e B", level="6e", school_year=cls.year)
        cls.class_b.teachers.add(cls.prof2)

        def student(num, first, school_class, **kw):
            return Student.objects.create(
                registration_number=num,
                first_name=first,
                last_name="Test",
                birth_date=date(2014, 1, 1),
                sex="F",
                school_class=school_class,
                **kw,
            )

        cls.alice = student("S1", "Alice", cls.class_a, user=cls.eleve_user)
        cls.alice.parents.add(cls.parent)
        cls.bob = student("S2", "Bob", cls.class_b)
        cls.maths = Subject.objects.create(name="Mathématiques", code="MATH")
        cls.french = Subject.objects.create(name="Français", code="FR")

    def as_user(self, user):
        self.client.force_authenticate(user)
        return self.client


class EvaluationAndGradeTests(AcademicsTestBase):
    def evaluation(self, school_class=None, **kw):
        defaults = {
            "school_class": school_class or self.class_a,
            "subject": self.maths,
            "teacher": self.prof,
            "title": "Devoir 1",
            "date": date(2026, 10, 1),
            "term": 1,
        }
        defaults.update(kw)
        return Evaluation.objects.create(**defaults)

    def test_teacher_creates_evaluation_only_in_own_class(self):
        payload = {"subject": self.maths.id, "title": "Interro", "date": "2026-10-02", "term": 1}
        ok = self.as_user(self.prof_user).post("/api/evaluations/", {**payload, "school_class": self.class_a.id})
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertEqual(ok.data["teacher"], self.prof.id)
        refused = self.as_user(self.prof_user).post("/api/evaluations/", {**payload, "school_class": self.class_b.id})
        self.assertEqual(refused.status_code, 400)

    def test_parent_and_student_cannot_write(self):
        ev = self.evaluation()
        for user in (self.parent, self.eleve_user):
            response = self.as_user(user).post(
                "/api/grades/", {"evaluation": ev.id, "student": self.alice.id, "score": 20}
            )
            self.assertEqual(response.status_code, 403)

    def test_grade_rules(self):
        ev = self.evaluation()
        client = self.as_user(self.prof_user)
        over = client.post("/api/grades/", {"evaluation": ev.id, "student": self.alice.id, "score": "21"})
        self.assertEqual(over.status_code, 400)
        wrong_class = client.post("/api/grades/", {"evaluation": ev.id, "student": self.bob.id, "score": "10"})
        self.assertEqual(wrong_class.status_code, 400)
        empty = client.post("/api/grades/", {"evaluation": ev.id, "student": self.alice.id})
        self.assertEqual(empty.status_code, 400)
        ok = client.post("/api/grades/", {"evaluation": ev.id, "student": self.alice.id, "score": "15.5"})
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.CREATE, target_type="academics.Grade").exists())

    def test_other_teacher_cannot_grade_or_see(self):
        ev = self.evaluation()
        Grade.objects.create(evaluation=ev, student=self.alice, score=Decimal("12"))
        client = self.as_user(self.prof2_user)
        self.assertEqual(client.get("/api/grades/").data["count"], 0)
        response = client.post("/api/grades/", {"evaluation": ev.id, "student": self.alice.id, "score": "1"})
        self.assertIn(response.status_code, (400, 403))

    def test_family_sees_only_own_grades(self):
        ev_a = self.evaluation()
        ev_b = self.evaluation(school_class=self.class_b, teacher=self.prof2)
        Grade.objects.create(evaluation=ev_a, student=self.alice, score=Decimal("12"))
        Grade.objects.create(evaluation=ev_b, student=self.bob, score=Decimal("8"))
        for user in (self.parent, self.eleve_user):
            rows = self.as_user(user).get("/api/grades/").data["results"]
            self.assertEqual([r["student"] for r in rows], [self.alice.id])

    def test_teacher_cannot_delete_grade(self):
        grade = Grade.objects.create(evaluation=self.evaluation(), student=self.alice, score=Decimal("12"))
        self.assertEqual(self.as_user(self.prof_user).delete(f"/api/grades/{grade.id}/").status_code, 403)

    def test_evaluation_with_grades_cannot_be_deleted(self):
        ev = self.evaluation()
        Grade.objects.create(evaluation=ev, student=self.alice, score=Decimal("12"))
        self.assertEqual(self.as_user(self.prof_user).delete(f"/api/evaluations/{ev.id}/").status_code, 403)

    def test_report_card_weighted_averages(self):
        ev1 = self.evaluation(coefficient=Decimal("1"))
        ev2 = self.evaluation(title="Devoir 2", coefficient=Decimal("2"), max_score=Decimal("10"))
        ev3 = self.evaluation(title="Dictée", subject=self.french)
        ev_t2 = self.evaluation(title="T2", term=2)
        Grade.objects.create(evaluation=ev1, student=self.alice, score=Decimal("10"))  # 10/20, coef 1
        Grade.objects.create(evaluation=ev2, student=self.alice, score=Decimal("8"))  # 16/20, coef 2
        Grade.objects.create(evaluation=ev3, student=self.alice, score=Decimal("14"))
        Grade.objects.create(evaluation=ev_t2, student=self.alice, score=Decimal("0"))
        Absence.objects.create(student=self.alice, date=date(2026, 10, 3))

        response = self.as_user(self.parent).get(f"/api/students/{self.alice.id}/report-card/?term=1")
        self.assertEqual(response.status_code, 200)
        averages = {s["subject"]: s["average"] for s in response.data["subjects"]}
        self.assertEqual(averages, {"Mathématiques": "14.00", "Français": "14.00"})
        self.assertEqual(response.data["overall_average"], "14.00")
        self.assertEqual(response.data["unjustified_absences"], 1)

    def test_report_card_hidden_from_other_families(self):
        response = self.as_user(self.parent).get(f"/api/students/{self.bob.id}/report-card/?term=1")
        self.assertEqual(response.status_code, 404)


class AbsenceTests(AcademicsTestBase):
    def test_teacher_records_absence_in_own_class(self):
        client = self.as_user(self.prof_user)
        ok = client.post("/api/absences/", {"student": self.alice.id, "date": "2026-10-05", "period": "8h-10h"})
        self.assertEqual(ok.status_code, 201, ok.data)
        self.assertEqual(ok.data["recorded_by"], self.prof_user.id)
        refused = client.post("/api/absences/", {"student": self.bob.id, "date": "2026-10-05"})
        self.assertEqual(refused.status_code, 400)

    def test_only_direction_justifies(self):
        absence = Absence.objects.create(student=self.alice, date=date(2026, 10, 5), recorded_by=self.prof_user)
        url = f"/api/absences/{absence.id}/"
        self.assertEqual(self.as_user(self.prof_user).patch(url, {"is_justified": True}).status_code, 400)
        response = self.as_user(self.direction).patch(url, {"is_justified": True, "reason": "Certificat médical"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.UPDATE, target_type="academics.Absence").exists())

    def test_visibility(self):
        Absence.objects.create(student=self.alice, date=date(2026, 10, 5))
        Absence.objects.create(student=self.bob, date=date(2026, 10, 5))
        self.assertEqual(self.as_user(self.direction).get("/api/absences/").data["count"], 2)
        self.assertEqual(self.as_user(self.prof_user).get("/api/absences/").data["count"], 1)
        self.assertEqual(self.as_user(self.parent).get("/api/absences/").data["count"], 1)
        self.assertEqual(self.as_user(self.parent).post("/api/absences/", {}).status_code, 403)


class EnrollmentTests(AcademicsTestBase):
    def test_validating_enrollment_places_student(self):
        client = self.as_user(self.direction)
        response = client.post(
            "/api/enrollments/",
            {"student": self.bob.id, "school_year": self.year.id, "school_class": self.class_b.id, "status": "PENDING"},
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.bob.school_class = None
        self.bob.save()
        client.patch(f"/api/enrollments/{response.data['id']}/", {"status": "VALIDATED"})
        self.bob.refresh_from_db()
        self.assertEqual(self.bob.school_class, self.class_b)

    def test_capacity_and_year_checks(self):
        Enrollment.objects.create(
            student=self.alice, school_year=self.year, school_class=self.class_a, status="VALIDATED"
        )
        client = self.as_user(self.direction)
        full = client.post(
            "/api/enrollments/",
            {
                "student": self.bob.id,
                "school_year": self.year.id,
                "school_class": self.class_a.id,
                "status": "VALIDATED",
            },
        )
        self.assertEqual(full.status_code, 400)
        other_year = SchoolYear.objects.create(
            label="2027-2028", start_date=date(2027, 9, 1), end_date=date(2028, 7, 1)
        )
        mismatch = client.post(
            "/api/enrollments/",
            {"student": self.bob.id, "school_year": other_year.id, "school_class": self.class_b.id},
        )
        self.assertEqual(mismatch.status_code, 400)

    def test_teacher_cannot_enroll_and_delete_is_refused(self):
        payload = {"student": self.bob.id, "school_year": self.year.id, "school_class": self.class_b.id}
        self.assertEqual(self.as_user(self.prof_user).post("/api/enrollments/", payload).status_code, 403)
        enrollment = Enrollment.objects.create(student=self.bob, school_year=self.year, school_class=self.class_b)
        self.assertEqual(self.as_user(self.direction).delete(f"/api/enrollments/{enrollment.id}/").status_code, 403)
