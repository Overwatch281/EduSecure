from datetime import date

from rest_framework.test import APITestCase

from academics.models import Absence, Evaluation, Grade, Subject
from accounts.models import Role, User
from school.models import SchoolClass, SchoolYear, Student, Teacher

from .models import Announcement, Notification


class NotificationTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        mk = lambda name, role: User.objects.create_user(name, password="x", role=role)  # noqa: E731
        cls.direction = mk("dir", Role.DIRECTION)
        cls.teacher_user = mk("prof", Role.TEACHER)
        cls.other_teacher_user = mk("prof2", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        cls.student_user = mk("eleve", Role.STUDENT)
        cls.other_parent = mk("parent2", Role.PARENT)

        year = SchoolYear.objects.create(
            label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1), is_current=True
        )
        cls.teacher = Teacher.objects.create(user=cls.teacher_user, staff_number="E001")
        Teacher.objects.create(user=cls.other_teacher_user, staff_number="E002")
        cls.class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        cls.class_a.teachers.add(cls.teacher)
        cls.class_b = SchoolClass.objects.create(name="6e B", level="6e", school_year=year)
        cls.alice = Student.objects.create(
            registration_number="S001",
            first_name="Alice",
            last_name="Kone",
            birth_date=date(2014, 3, 2),
            sex="F",
            school_class=cls.class_a,
            user=cls.student_user,
        )
        cls.alice.parents.add(cls.parent)
        cls.bob = Student.objects.create(
            registration_number="S002",
            first_name="Bob",
            last_name="Traore",
            birth_date=date(2014, 5, 9),
            sex="M",
            school_class=cls.class_b,
        )
        cls.bob.parents.add(cls.other_parent)
        cls.maths = Subject.objects.create(name="Mathématiques", code="MATH")

    def titles(self, user):
        return list(Notification.objects.filter(recipient=user).values_list("title", flat=True))

    def test_grade_notifies_student_and_parents_only(self):
        ev = Evaluation.objects.create(
            school_class=self.class_a,
            subject=self.maths,
            teacher=self.teacher,
            title="DS 1",
            date=date(2026, 10, 1),
            term=1,
            max_score=20,
        )
        Grade.objects.create(evaluation=ev, student=self.alice, score=15)
        self.assertEqual(self.titles(self.parent), ["Nouvelle note en Mathématiques"])
        self.assertEqual(self.titles(self.student_user), ["Nouvelle note en Mathématiques"])
        self.assertEqual(self.titles(self.other_parent), [])

    def test_absence_and_justification(self):
        absence = Absence.objects.create(student=self.alice, date=date(2026, 10, 2))
        absence.is_justified, absence.reason = True, "Malade"
        absence.save()
        titles = self.titles(self.parent)
        self.assertEqual(len(titles), 2)
        self.assertIn("Absence justifiée", titles)

    def test_list_is_private_and_mark_read(self):
        Notification.objects.create(recipient=self.parent, title="A")
        other = Notification.objects.create(recipient=self.other_parent, title="B")
        self.client.force_authenticate(self.parent)
        response = self.client.get("/api/notifications/")
        self.assertEqual([n["title"] for n in response.data["results"]], ["A"])
        self.assertEqual(self.client.get("/api/notifications/unread_count/").data["count"], 1)
        # Impossible de marquer la notification d'un autre.
        self.assertEqual(self.client.post(f"/api/notifications/{other.id}/read/").status_code, 404)
        self.assertEqual(self.client.post("/api/notifications/read_all/").data["updated"], 1)
        self.assertEqual(self.client.get("/api/notifications/unread_count/").data["count"], 0)
        other.refresh_from_db()
        self.assertFalse(other.is_read)

    def test_class_announcement_reaches_class_only(self):
        self.client.force_authenticate(self.teacher_user)
        response = self.client.post(
            "/api/announcements/",
            {"title": "Sortie", "body": "Vendredi", "audience": "CLASS", "school_class": self.class_a.id},
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIn("Annonce : Sortie", self.titles(self.parent))
        self.assertIn("Annonce : Sortie", self.titles(self.student_user))
        self.assertEqual(self.titles(self.other_parent), [])
        # Visible par la famille de la classe, pas par l'autre.
        self.client.force_authenticate(self.other_parent)
        self.assertEqual(self.client.get("/api/announcements/").data["count"], 0)
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.get("/api/announcements/").data["count"], 1)

    def test_teacher_restrictions(self):
        self.client.force_authenticate(self.teacher_user)
        r = self.client.post("/api/announcements/", {"title": "x", "body": "y", "audience": "ALL"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.client.post(
            "/api/announcements/",
            {"title": "x", "body": "y", "audience": "CLASS", "school_class": self.class_b.id},
            format="json",
        )
        self.assertEqual(r.status_code, 400)

    def test_families_cannot_publish(self):
        self.client.force_authenticate(self.parent)
        r = self.client.post("/api/announcements/", {"title": "x", "body": "y", "audience": "ALL"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_direction_announces_to_all(self):
        self.client.force_authenticate(self.direction)
        r = self.client.post("/api/announcements/", {"title": "Rentrée", "body": "Lundi"}, format="json")
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Announcement.objects.get().audience, "ALL")
        for user in (self.parent, self.other_parent, self.teacher_user):
            self.assertIn("Annonce : Rentrée", self.titles(user))
        self.assertEqual(self.titles(self.direction), [])

    def test_dashboard_by_role(self):
        self.client.force_authenticate(self.direction)
        data = self.client.get("/api/dashboard/").data
        self.assertEqual(data["students_total"], 2)
        self.assertIn("security_alerts", data)

        ev = Evaluation.objects.create(
            school_class=self.class_a,
            subject=self.maths,
            teacher=self.teacher,
            title="DS 1",
            date=date(2026, 10, 1),
            term=1,
            max_score=20,
        )
        self.client.force_authenticate(self.teacher_user)
        data = self.client.get("/api/dashboard/").data
        self.assertEqual(data["classes_count"], 1)
        self.assertEqual([e["id"] for e in data["to_grade"]], [ev.id])
        self.assertNotIn("students_total", data)

        Grade.objects.create(evaluation=ev, student=self.alice, score="12.50")
        data = self.client.get("/api/dashboard/").data
        self.assertEqual(data["subject_averages"], [{"subject": self.maths.name, "average": 12.5, "count": 1}])
        self.client.force_authenticate(self.parent)
        data = self.client.get("/api/dashboard/").data
        self.assertEqual([c["id"] for c in data["children"]], [self.alice.id])
        self.assertEqual(data["children"][0]["latest_grades"][0]["result"], "12,5/20")
        self.assertEqual(data["unread_notifications"], 1)
        self.assertNotIn("students_total", data)
