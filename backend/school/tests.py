from datetime import date

from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditAction, AuditLog

from .models import SchoolClass, SchoolYear, Student, Teacher


class SchoolAccessTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        mk = lambda name, role: User.objects.create_user(name, password="x", role=role)  # noqa: E731
        cls.direction = mk("dir", Role.DIRECTION)
        cls.teacher_user = mk("prof", Role.TEACHER)
        cls.other_teacher_user = mk("prof2", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        cls.student_user = mk("eleve", Role.STUDENT)

        cls.year = SchoolYear.objects.create(
            label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1), is_current=True
        )
        cls.teacher = Teacher.objects.create(user=cls.teacher_user, staff_number="E001")
        cls.other_teacher = Teacher.objects.create(user=cls.other_teacher_user, staff_number="E002")
        cls.class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=cls.year, capacity=2)
        cls.class_a.teachers.add(cls.teacher)
        cls.class_b = SchoolClass.objects.create(name="6e B", level="6e", school_year=cls.year)
        cls.class_b.teachers.add(cls.other_teacher)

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

    def ids(self, user, url):
        self.client.force_authenticate(user)
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return {row["id"] for row in response.data["results"]}

    def test_anonymous_is_rejected(self):
        self.assertEqual(self.client.get("/api/students/").status_code, 401)

    def test_direction_sees_everything(self):
        self.assertEqual(self.ids(self.direction, "/api/students/"), {self.alice.id, self.bob.id})

    def test_teacher_sees_only_own_classes(self):
        self.assertEqual(self.ids(self.teacher_user, "/api/students/"), {self.alice.id})
        self.assertEqual(self.ids(self.teacher_user, "/api/classes/"), {self.class_a.id})

    def test_teacher_cannot_open_other_student(self):
        self.client.force_authenticate(self.teacher_user)
        self.assertEqual(self.client.get(f"/api/students/{self.bob.id}/").status_code, 404)

    def test_parent_sees_only_children(self):
        self.assertEqual(self.ids(self.parent, "/api/students/"), {self.alice.id})

    def test_student_sees_only_self(self):
        self.assertEqual(self.ids(self.student_user, "/api/students/"), {self.alice.id})
        self.assertEqual(self.ids(self.student_user, "/api/classes/"), {self.class_a.id})

    def test_only_staff_can_write(self):
        payload = {
            "registration_number": "S003",
            "first_name": "C",
            "last_name": "D",
            "birth_date": "2014-01-01",
            "sex": "F",
        }
        for user in (self.teacher_user, self.parent, self.student_user):
            self.client.force_authenticate(user)
            self.assertEqual(self.client.post("/api/students/", payload).status_code, 403)
        self.client.force_authenticate(self.direction)
        response = self.client.post("/api/students/", payload)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.CREATE, target_type="school.Student").exists())

    def test_update_is_audited_with_changes(self):
        self.client.force_authenticate(self.direction)
        self.client.patch(f"/api/students/{self.bob.id}/", {"first_name": "Robert"})
        entry = AuditLog.objects.get(action=AuditAction.UPDATE)
        self.assertEqual(entry.details["changements"]["first_name"], {"avant": "Bob", "après": "Robert"})

    def test_delete_deactivates_student(self):
        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.delete(f"/api/students/{self.bob.id}/").status_code, 204)
        self.bob.refresh_from_db()
        self.assertFalse(self.bob.is_active)

    def test_parent_must_have_parent_role(self):
        self.client.force_authenticate(self.direction)
        response = self.client.patch(
            f"/api/students/{self.bob.id}/", {"parents": [self.teacher_user.id]}, format="json"
        )
        self.assertEqual(response.status_code, 400)

    def test_class_capacity_is_enforced(self):
        Student.objects.create(
            registration_number="S010",
            first_name="E",
            last_name="F",
            birth_date=date(2014, 1, 1),
            sex="F",
            school_class=self.class_a,
        )
        self.client.force_authenticate(self.direction)
        response = self.client.patch(f"/api/students/{self.bob.id}/", {"school_class": self.class_a.id})
        self.assertEqual(response.status_code, 400)

    def test_teacher_profile_requires_teacher_role(self):
        self.client.force_authenticate(self.direction)
        response = self.client.post("/api/teachers/", {"user": self.parent.id, "staff_number": "E009"})
        self.assertEqual(response.status_code, 400)

    def test_school_year_dates_are_checked(self):
        self.client.force_authenticate(self.direction)
        response = self.client.post(
            "/api/school-years/", {"label": "2027-2028", "start_date": "2027-09-01", "end_date": "2027-01-01"}
        )
        self.assertEqual(response.status_code, 400)

    def test_page_size_is_capped(self):
        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.get("/api/students/?page_size=1").data["next"] is not None, True)
        response = self.client.get("/api/students/?page_size=100000")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["results"]), 2)


class StructureTests(APITestCase):
    def setUp(self):
        self.direction = User.objects.create_user("dir2", password="x", role=Role.DIRECTION)
        self.prof = User.objects.create_user("prof3", password="x", role=Role.TEACHER)
        self.year = SchoolYear.objects.create(label="2030-2031", start_date=date(2030, 9, 1), end_date=date(2031, 7, 1))

    def test_direction_builds_structure(self):
        self.client.force_authenticate(self.direction)
        dep = self.client.post("/api/departments/", {"name": "Sciences", "code": "SCI"})
        self.assertEqual(dep.status_code, 201, dep.data)
        prog = self.client.post(
            "/api/programs/",
            {"name": "Licence Informatique", "code": "L-INFO", "cycle": "BACHELOR", "department": dep.data["id"]},
        )
        self.assertEqual(prog.status_code, 201, prog.data)
        cls = self.client.post(
            "/api/classes/",
            {"name": "L1 Info", "level": "L1", "school_year": self.year.id, "program": prog.data["id"]},
        )
        self.assertEqual(cls.status_code, 201, cls.data)
        self.assertEqual(cls.data["program_name"], "Licence Informatique")
        listed = self.client.get(f"/api/classes/?program={prog.data['id']}").data
        self.assertEqual(listed["count"], 1)
        self.assertEqual(self.client.get("/api/programs/").data["results"][0]["class_count"], 1)

    def test_teacher_reads_but_cannot_write(self):
        self.client.force_authenticate(self.prof)
        self.assertEqual(self.client.get("/api/programs/").status_code, 200)
        self.assertEqual(self.client.post("/api/departments/", {"name": "X", "code": "X"}).status_code, 403)
