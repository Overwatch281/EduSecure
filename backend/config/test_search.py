from datetime import date

from rest_framework.test import APITestCase

from accounts.models import Role, User
from school.models import SchoolClass, SchoolYear, Student


class SearchTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        year = SchoolYear.objects.create(label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        cls.a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        cls.b = SchoolClass.objects.create(name="6e B", level="6e", school_year=year)
        cls.alice = Student.objects.create(
            registration_number="M-001",
            first_name="Alice",
            last_name="Kone",
            school_class=cls.a,
            birth_date=date(2014, 1, 1),
            sex="F",
        )
        cls.bruno = Student.objects.create(
            registration_number="M-002",
            first_name="Bruno",
            last_name="Kone",
            school_class=cls.b,
            birth_date=date(2014, 1, 1),
            sex="F",
        )
        cls.direction = User.objects.create_user("dir", password="x", role=Role.DIRECTION)
        cls.admin = User.objects.create_user("root-kone", password="x", role=Role.ADMIN)
        cls.parent = User.objects.create_user("p", password="x", role=Role.PARENT)
        cls.alice.parents.add(cls.parent)

    def search(self, user, q):
        self.client.force_authenticate(user)
        r = self.client.get("/api/search/", {"q": q})
        self.assertEqual(r.status_code, 200, r.content)
        return {g["key"]: [i["title"] for i in g["items"]] for g in r.data["groups"]}

    def test_staff_search(self):
        found = self.search(self.direction, "kone")
        self.assertEqual(sorted(found["students"]), ["KONE Alice", "KONE Bruno"])
        self.assertNotIn("accounts", found)  # la direction ne voit pas le compte administrateur
        self.assertEqual(self.search(self.direction, "kone ali")["students"], ["KONE Alice"])
        self.assertEqual(self.search(self.direction, "M-002")["students"], ["KONE Bruno"])
        self.assertEqual(self.search(self.direction, "k"), {})
        self.assertEqual(self.search(self.admin, "kone")["accounts"], ["root-kone"])

    def test_family_sees_only_own(self):
        found = self.search(self.parent, "kone")
        self.assertEqual(found["students"], ["KONE Alice"])
        self.assertNotIn("classes", found)
        self.assertNotIn("accounts", found)
