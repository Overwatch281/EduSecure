from datetime import date

from rest_framework.test import APITestCase

from accounts.models import Role, User
from school.models import SchoolCertificate, SchoolClass, SchoolYear, Student


class SchoolCertificateTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.year = SchoolYear.objects.create(
            label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1), is_current=True
        )
        old = SchoolYear.objects.create(label="2025-2026", start_date=date(2025, 9, 1), end_date=date(2026, 7, 1))
        cls.cls6a = SchoolClass.objects.create(name="6e A", level="6e", school_year=cls.year)
        cls.old_class = SchoolClass.objects.create(name="CM2", level="CM2", school_year=old)
        cls.parent = User.objects.create_user("p", password="x", role=Role.PARENT)
        cls.other_parent = User.objects.create_user("p2", password="x", role=Role.PARENT)
        cls.direction = User.objects.create_user("d", password="x", role=Role.DIRECTION)
        cls.teacher = User.objects.create_user("t", password="x", role=Role.TEACHER)
        cls.alice = Student.objects.create(
            registration_number="A1",
            first_name="Alice",
            last_name="Kone",
            birth_date=date(2014, 2, 3),
            sex="F",
            school_class=cls.cls6a,
        )
        cls.alice.parents.add(cls.parent)
        cls.bob = Student.objects.create(
            registration_number="B1",
            first_name="Bob",
            last_name="Yao",
            birth_date=date(2014, 2, 3),
            sex="M",
            school_class=cls.old_class,
        )
        cls.bob.parents.add(cls.parent)

    def url(self, student):
        return f"/api/students/{student.id}/school-certificate/"

    def test_parent_gets_one_certificate_per_year(self):
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.get(self.url(self.alice)).data, {"code": None, "eligible": True})
        self.assertFalse(self.client.get(self.url(self.bob)).data["eligible"])
        r = self.client.post(self.url(self.alice))
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual((r.data["student_name"], r.data["class_name"]), ("Alice KONE", "6e A"))
        self.assertTrue(r.data["qr_svg"].startswith("data:image/svg+xml"))
        again = self.client.post(self.url(self.alice))
        self.assertEqual((again.status_code, again.data["code"]), (200, r.data["code"]))
        self.assertEqual(SchoolCertificate.objects.count(), 1)
        # Vérification publique : prénom et initiale seulement.
        self.client.force_authenticate(None)
        v = self.client.get(f"/api/verify/{r.data['code']}/")
        self.assertEqual((v.status_code, v.data["student"], v.data["valid"]), (200, "Alice K.", True))
        self.assertNotIn("birth_date", v.data)

    def test_class_change_and_revoke(self):
        self.client.force_authenticate(self.direction)
        first = self.client.post(self.url(self.alice)).data
        self.alice.school_class = SchoolClass.objects.create(name="6e B", level="6e", school_year=self.year)
        self.alice.save()
        second = self.client.post(self.url(self.alice)).data
        self.assertNotEqual(first["code"], second["code"])
        self.assertEqual(second["class_name"], "6e B")
        self.assertEqual(self.client.post(f"/api/school-certificates/{second['id']}/revoke/").status_code, 200)
        self.client.force_authenticate(None)
        self.assertFalse(self.client.get(f"/api/verify/{second['code']}/").data["valid"])

    def test_refusals(self):
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.post(self.url(self.bob)).status_code, 400)  # pas inscrit cette année
        self.client.force_authenticate(self.other_parent)
        self.assertEqual(self.client.post(self.url(self.alice)).status_code, 404)
        self.client.force_authenticate(self.teacher)
        self.assertEqual(self.client.post(self.url(self.alice)).status_code, 403)
        self.client.force_authenticate(self.parent)
        cert = self.client.post(self.url(self.alice)).data
        self.assertEqual(self.client.post(f"/api/school-certificates/{cert['id']}/revoke/").status_code, 403)
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/verify/00000000-0000-0000-0000-000000000000/").status_code, 404)
