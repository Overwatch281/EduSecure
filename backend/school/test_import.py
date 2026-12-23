import io
from datetime import date

from openpyxl import Workbook
from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditLog
from school.models import SchoolClass, SchoolYear, Student


def csv_file(text, name="eleves.csv", encoding="utf-8"):
    f = io.BytesIO(text.encode(encoding))
    f.name = name
    return f


class StudentImportTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        year = SchoolYear.objects.create(
            label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1), is_current=True
        )
        cls.cls6a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        cls.direction = User.objects.create_user("dir", password="x", role=Role.DIRECTION)
        cls.teacher = User.objects.create_user("prof", password="x", role=Role.TEACHER)
        Student.objects.create(
            registration_number="M-9", first_name="Old", last_name="Name", birth_date=date(2014, 1, 1), sex="M"
        )

    def post(self, f, **extra):
        self.client.force_authenticate(self.direction)
        return self.client.post("/api/students/import/", {"file": f, **extra}, format="multipart")

    GOOD = (
        "Matricule;Nom;Prénom;Date de naissance;Sexe;Classe\n"
        "M-1;Koné;Awa;03/02/2014;F;6e a\n"
        "M-2;Traoré;Ali;2014-05-06;Garçon;\n"
    )

    def test_check_then_commit(self):
        r = self.post(csv_file(self.GOOD))
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual((r.data["created"], r.data["errors"], r.data["saved"]), (2, [], False))
        self.assertFalse(Student.objects.filter(registration_number="M-1").exists())
        r = self.post(csv_file(self.GOOD, encoding="cp1252"), commit="1")
        self.assertTrue(r.data["saved"])
        awa = Student.objects.get(registration_number="M-1")
        self.assertEqual(
            (awa.last_name, awa.sex, awa.school_class, awa.birth_date), ("Koné", "F", self.cls6a, date(2014, 2, 3))
        )
        self.assertTrue(AuditLog.objects.filter(details__import_eleves__crees=2).exists())

    def test_errors_block_everything(self):
        text = (
            "matricule,nom,prenom,naissance,sexe,classe\n"
            "M-1,A,B,31/02/2014,F,\n"
            "M-1,C,D,01/01/2014,X,9e Z\n"
            "M-9,E,F,01/01/2014,M,\n"
            "M-3,G,H,01/01/2014,M,\n"
        )
        r = self.post(csv_file(text), commit="1")
        self.assertFalse(r.data["saved"])
        rows = [e["row"] for e in r.data["errors"]]
        self.assertEqual(rows, [2, 3, 4])
        self.assertIn("inconnue", r.data["errors"][1]["message"])
        self.assertIn("existe déjà", r.data["errors"][2]["message"])
        self.assertFalse(Student.objects.filter(registration_number="M-3").exists())

    def test_update_existing_and_xlsx(self):
        wb = Workbook()
        ws = wb.active
        ws.append(["Matricule", "Nom", "Prénoms", "Né le", "Sexe", "Classe"])
        ws.append(["M-9", "Nouveau", "Nom", date(2013, 4, 5), "M", "6e A"])
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        buf.name = "eleves.xlsx"
        r = self.post(buf, commit="1", update="1")
        self.assertTrue(r.data["saved"], r.data)
        self.assertEqual(r.data["updated"], 1)
        s = Student.objects.get(registration_number="M-9")
        self.assertEqual((s.last_name, s.birth_date, s.school_class), ("Nouveau", date(2013, 4, 5), self.cls6a))

    def test_bad_files_and_permissions(self):
        self.assertEqual(self.post(csv_file("nom;prenom\nA;B\n")).status_code, 400)
        self.assertEqual(self.post(csv_file("x", name="eleves.pdf")).status_code, 400)
        self.assertEqual(self.post(csv_file("pas un zip", name="e.xlsx")).status_code, 400)
        self.client.force_authenticate(self.teacher)
        r = self.client.post("/api/students/import/", {"file": csv_file(self.GOOD)}, format="multipart")
        self.assertEqual(r.status_code, 403)
