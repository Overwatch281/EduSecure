import shutil
import tempfile
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from accounts.models import Role, User
from audit.models import AuditAction, AuditLog
from school.models import SchoolClass, SchoolYear, Student, Teacher

from .models import Document

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32

MEDIA = tempfile.mkdtemp()


@override_settings(MEDIA_ROOT=MEDIA, DOCUMENT_MAX_SIZE=1024)
class DocumentTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    @classmethod
    def setUpTestData(cls):
        def mk(name, role):
            return User.objects.create_user(name, password="x", role=role)

        cls.direction = mk("dir", Role.DIRECTION)
        cls.prof_user = mk("prof", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        cls.other_parent = mk("parent2", Role.PARENT)
        cls.eleve = mk("eleve", Role.STUDENT)
        year = SchoolYear.objects.create(label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        prof = Teacher.objects.create(user=cls.prof_user, staff_number="E1")
        cls.class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        cls.class_a.teachers.add(prof)
        cls.alice = Student.objects.create(
            registration_number="S1",
            first_name="Alice",
            last_name="K",
            birth_date=date(2014, 1, 1),
            sex="F",
            school_class=cls.class_a,
            user=cls.eleve,
        )
        cls.alice.parents.add(cls.parent)
        cls.bob = Student.objects.create(
            registration_number="S2", first_name="Bob", last_name="T", birth_date=date(2014, 1, 1), sex="M"
        )

    def upload(self, user, content=PDF, name="certificat.pdf", student=None, **extra):
        self.client.force_authenticate(user)
        data = {
            "student": (student or self.alice).id,
            "title": "Certificat médical",
            "category": "CERTIFICATE",
            "file": SimpleUploadedFile(name, content, content_type="application/pdf"),
            **extra,
        }
        return self.client.post("/api/documents/", data, format="multipart")

    def test_direction_uploads_and_downloads(self):
        response = self.upload(self.direction)
        self.assertEqual(response.status_code, 201, response.data)
        self.assertNotIn("file", response.data)
        doc = Document.objects.get()
        self.assertNotIn("certificat", doc.file.name)  # nom aléatoire sur le disque
        self.assertEqual(doc.content_type, "application/pdf")
        self.assertEqual(len(doc.sha256), 64)

        download = self.client.get(f"/api/documents/{doc.id}/download/")
        self.assertEqual(download.status_code, 200)
        self.assertEqual(b"".join(download.streaming_content), PDF)
        self.assertIn("attachment", download["Content-Disposition"])
        self.assertEqual(download["X-Content-Type-Options"], "nosniff")
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.DOWNLOAD).exists())

    def test_rejects_disguised_and_unsupported_files(self):
        html = self.upload(self.direction, content=b"<html><script>alert(1)</script>", name="x.pdf")
        self.assertEqual(html.status_code, 400)
        wrong_ext = self.upload(self.direction, content=PNG, name="image.pdf")
        self.assertEqual(wrong_ext.status_code, 400)
        png = self.upload(self.direction, content=PNG, name="scan.png")
        self.assertEqual(png.status_code, 201, png.data)

    def test_rejects_too_large_and_empty(self):
        self.assertEqual(self.upload(self.direction, content=PDF + b"0" * 2048).status_code, 400)
        self.assertEqual(self.upload(self.direction, content=b"").status_code, 400)

    def test_parent_uploads_justification_for_own_child_only(self):
        response = self.upload(self.parent, category="REPORT", visible_to_family="false")
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(response.data["category"], "JUSTIFICATION")
        self.assertTrue(response.data["visible_to_family"])
        self.assertEqual(self.upload(self.parent, student=self.bob).status_code, 403)

    def test_student_cannot_upload(self):
        self.assertEqual(self.upload(self.eleve).status_code, 403)

    def test_teacher_uploads_for_own_class_only(self):
        self.assertEqual(self.upload(self.prof_user).status_code, 201)
        self.assertEqual(self.upload(self.prof_user, student=self.bob).status_code, 403)

    def test_family_visibility(self):
        self.upload(self.direction, visible_to_family="false")
        visible = self.upload(self.direction, title="Visible")
        self.assertEqual(visible.status_code, 201, visible.data)
        for user in (self.parent, self.eleve):
            self.client.force_authenticate(user)
            titles = [d["title"] for d in self.client.get("/api/documents/").data["results"]]
            self.assertEqual(titles, ["Visible"])
        hidden = Document.objects.get(visible_to_family=False)
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.get(f"/api/documents/{hidden.id}/download/").status_code, 404)
        denied = AuditLog.objects.get(action=AuditAction.ACCESS_DENIED)
        self.assertEqual((denied.username, denied.target_id), ("parent", str(hidden.id)))
        self.client.force_authenticate(self.other_parent)
        self.assertEqual(self.client.get("/api/documents/").data["count"], 0)

    def test_only_direction_deletes_and_file_is_removed(self):
        self.upload(self.parent)
        doc = Document.objects.get()
        path = doc.file.path
        self.client.force_authenticate(self.parent)
        self.assertEqual(self.client.delete(f"/api/documents/{doc.id}/").status_code, 403)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.ACCESS_DENIED, username="parent").exists())
        self.client.force_authenticate(self.direction)
        self.assertEqual(self.client.delete(f"/api/documents/{doc.id}/").status_code, 204)
        import os

        self.assertFalse(os.path.exists(path))

    def test_file_cannot_be_replaced(self):
        self.upload(self.direction)
        doc = Document.objects.get()
        self.client.force_authenticate(self.direction)
        response = self.client.patch(
            f"/api/documents/{doc.id}/",
            {"file": SimpleUploadedFile("autre.pdf", PDF)},
            format="multipart",
        )
        self.assertEqual(response.status_code, 400)
