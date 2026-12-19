from datetime import date

from rest_framework.test import APITestCase

from academics.models import Subject
from accounts.models import Role, User
from audit.models import AuditAction, AuditLog
from school.models import SchoolClass, SchoolYear, Student, Teacher

from .models import TimeSlot


class TimetableTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        def mk(name, role):
            return User.objects.create_user(name, password="x", role=role, first_name=name.title())

        cls.direction = mk("dir", Role.DIRECTION)
        cls.prof_user = mk("prof", Role.TEACHER)
        cls.prof2_user = mk("prof2", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        year = SchoolYear.objects.create(label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        cls.prof = Teacher.objects.create(user=cls.prof_user, staff_number="E1")
        cls.prof2 = Teacher.objects.create(user=cls.prof2_user, staff_number="E2")
        cls.class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        cls.class_b = SchoolClass.objects.create(name="6e B", level="6e", school_year=year)
        cls.class_a.teachers.add(cls.prof)
        cls.class_b.teachers.add(cls.prof, cls.prof2)
        student = Student.objects.create(
            registration_number="S1",
            first_name="A",
            last_name="B",
            birth_date=date(2014, 1, 1),
            sex="F",
            school_class=cls.class_a,
        )
        student.parents.add(cls.parent)
        cls.maths = Subject.objects.create(name="Maths", code="M")

    def slot(self, **kw):
        data = {
            "school_class": self.class_a.id,
            "subject": self.maths.id,
            "teacher": self.prof.id,
            "weekday": 1,
            "start_time": "08:00",
            "end_time": "10:00",
            "room": "Salle 1",
        }
        data.update(kw)
        self.client.force_authenticate(self.direction)
        return self.client.post("/api/timetable/", data, format="json")

    def test_direction_creates_slot_and_it_is_audited(self):
        response = self.slot()
        self.assertEqual(response.status_code, 201, response.data)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.CREATE, target_type="timetable.TimeSlot").exists())

    def test_end_must_follow_start(self):
        self.assertEqual(self.slot(start_time="10:00", end_time="09:00").status_code, 400)

    def test_teacher_must_be_assigned_to_class(self):
        self.assertEqual(self.slot(teacher=self.prof2.id).status_code, 400)

    def test_class_conflict(self):
        self.slot()
        response = self.slot(teacher=None, room="Salle 2", start_time="09:00", end_time="11:00")
        self.assertEqual(response.status_code, 400)
        self.assertIn("6e A a déjà cours", str(response.data))

    def test_teacher_conflict(self):
        self.slot()
        response = self.slot(school_class=self.class_b.id, room="Salle 2", start_time="09:30", end_time="10:30")
        self.assertEqual(response.status_code, 400)
        self.assertIn("enseigne déjà", str(response.data))

    def test_room_conflict_is_case_insensitive(self):
        self.slot()
        response = self.slot(school_class=self.class_b.id, teacher=self.prof2.id, room="salle 1")
        self.assertEqual(response.status_code, 400)
        self.assertIn("salle", str(response.data))

    def test_adjacent_slots_and_other_days_are_fine(self):
        self.slot()
        self.assertEqual(self.slot(start_time="10:00", end_time="11:00").status_code, 201)
        self.assertEqual(self.slot(weekday=2).status_code, 201)

    def test_editing_a_slot_does_not_conflict_with_itself(self):
        slot_id = self.slot().data["id"]
        response = self.client.patch(f"/api/timetable/{slot_id}/", {"end_time": "10:30"})
        self.assertEqual(response.status_code, 200, response.data)

    def test_visibility_and_write_rights(self):
        self.slot()
        self.slot(school_class=self.class_b.id, teacher=self.prof2.id, room="Salle 9")
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.get("/api/timetable/").data["count"], 1)
        self.assertEqual(self.client.post("/api/timetable/", {}).status_code, 403)
        self.client.force_authenticate(self.prof2_user)
        self.assertEqual(self.client.get("/api/timetable/?mine=true").data["count"], 1)
        self.client.force_authenticate(self.prof_user)
        self.assertEqual(self.client.post("/api/timetable/", {}).status_code, 403)
        self.assertEqual(TimeSlot.objects.count(), 2)
