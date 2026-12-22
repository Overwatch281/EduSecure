import io
import shutil
import tempfile
import zipfile
from datetime import date

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework.test import APITestCase

from academics.models import Subject
from accounts.models import Role, User
from audit.models import AuditAction, AuditLog
from notifications.models import Notification
from school.models import SchoolClass, SchoolYear, Student, Teacher

from .models import Completion, Course, Resource, Section

PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"
MEDIA = tempfile.mkdtemp()


def docx_bytes():
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("[Content_Types].xml", "<Types/>")
        archive.writestr("word/document.xml", "<w:document/>")
    return buffer.getvalue()


@override_settings(MEDIA_ROOT=MEDIA, COURSE_FILE_MAX_SIZE=64 * 1024)
class CourseTests(APITestCase):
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
        cls.prof2_user = mk("prof2", Role.TEACHER)
        cls.outsider_user = mk("prof3", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        cls.eleve = mk("eleve", Role.STUDENT)
        cls.eleve_b = mk("eleveb", Role.STUDENT)
        year = SchoolYear.objects.create(label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        cls.prof = Teacher.objects.create(user=cls.prof_user, staff_number="E1")
        cls.prof2 = Teacher.objects.create(user=cls.prof2_user, staff_number="E2")
        Teacher.objects.create(user=cls.outsider_user, staff_number="E3")
        cls.class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        cls.class_b = SchoolClass.objects.create(name="6e B", level="6e", school_year=year)
        cls.class_a.teachers.add(cls.prof, cls.prof2)
        cls.maths = Subject.objects.create(name="Mathématiques", code="MATH")
        cls.fr = Subject.objects.create(name="Français", code="FR")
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
        Student.objects.create(
            registration_number="S2",
            first_name="Bob",
            last_name="T",
            birth_date=date(2014, 1, 1),
            sex="M",
            school_class=cls.class_b,
            user=cls.eleve_b,
        )

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def make_course(self, published=True):
        course = Course.objects.create(
            school_class=self.class_a, subject=self.maths, teacher=self.prof, title="Maths 6e", is_published=published
        )
        section = Section.objects.create(course=course, title="Chapitre 1", position=1)
        return course, section

    # --- Cours ---

    def test_teacher_creates_course_for_own_class_in_own_name(self):
        r = self.as_(self.prof_user).post(
            "/api/courses/",
            {"school_class": self.class_a.id, "subject": self.maths.id, "title": "Maths", "teacher": self.prof2.id},
        )
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(Course.objects.get().teacher, self.prof)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.CREATE, target_type="courses.Course").exists())

    def test_teacher_cannot_create_course_for_other_class(self):
        r = self.as_(self.prof_user).post(
            "/api/courses/", {"school_class": self.class_b.id, "subject": self.maths.id, "title": "Maths"}
        )
        self.assertEqual(r.status_code, 403)

    def test_one_course_per_class_and_subject(self):
        self.make_course()
        r = self.as_(self.direction).post(
            "/api/courses/", {"school_class": self.class_a.id, "subject": self.maths.id, "title": "Doublon"}
        )
        self.assertEqual(r.status_code, 400)

    def test_students_only_see_published_courses_of_their_class(self):
        course, _ = self.make_course(published=False)
        self.assertEqual(self.as_(self.eleve).get("/api/courses/").data["count"], 0)
        course.is_published = True
        course.save()
        self.assertEqual(self.as_(self.eleve).get("/api/courses/").data["count"], 1)
        self.assertEqual(self.as_(self.parent).get("/api/courses/").data["count"], 1)
        self.assertEqual(self.as_(self.eleve_b).get("/api/courses/").data["count"], 0)
        self.assertEqual(self.as_(self.eleve_b).get(f"/api/courses/{course.id}/").status_code, 404)

    def test_only_responsible_teacher_edits(self):
        course, section = self.make_course()
        r = self.as_(self.prof2_user).patch(f"/api/courses/{course.id}/", {"title": "Piraté"})
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.prof2_user).post("/api/course-sections/", {"course": course.id, "title": "X"})
        self.assertEqual(r.status_code, 403)
        # Un enseignant d'une autre classe ne voit même pas le cours.
        r = self.as_(self.outsider_user).post("/api/course-sections/", {"course": course.id, "title": "X"})
        self.assertEqual(r.status_code, 403)
        r = self.as_(self.prof_user).patch(f"/api/courses/{course.id}/", {"title": "Algèbre"})
        self.assertEqual(r.status_code, 200)

    def test_publishing_notifies_students(self):
        course, _ = self.make_course(published=False)
        self.as_(self.prof_user).patch(f"/api/courses/{course.id}/", {"is_published": True}, format="json")
        self.assertTrue(Notification.objects.filter(recipient=self.eleve, link=f"/cours/{course.id}").exists())
        self.assertFalse(Notification.objects.filter(recipient=self.eleve_b).exists())

    def test_only_direction_deletes_course(self):
        course, _ = self.make_course()
        self.assertEqual(self.as_(self.prof_user).delete(f"/api/courses/{course.id}/").status_code, 403)
        self.assertEqual(self.as_(self.direction).delete(f"/api/courses/{course.id}/").status_code, 204)

    # --- Sections et ressources ---

    def test_hidden_section_and_resource_invisible_to_students(self):
        course, section = self.make_course()
        hidden = Section.objects.create(course=course, title="Brouillon", position=2, is_visible=False)
        Resource.objects.create(section=section, kind="PAGE", title="Cachée", body="x", is_visible=False)
        Resource.objects.create(section=section, kind="PAGE", title="Visible", body="x")
        data = self.as_(self.eleve).get(f"/api/courses/{course.id}/").data
        self.assertEqual([s["title"] for s in data["sections"]], ["Chapitre 1"])
        self.assertEqual([r["title"] for r in data["sections"][0]["resources"]], ["Visible"])
        data = self.as_(self.prof_user).get(f"/api/courses/{course.id}/").data
        self.assertEqual(len(data["sections"]), 2)
        self.assertEqual(self.as_(self.eleve).get(f"/api/course-sections/{hidden.id}/").status_code, 404)

    def test_add_link_page_and_file(self):
        course, section = self.make_course()
        c = self.as_(self.prof_user)
        r = c.post(
            "/api/course-resources/",
            {"section": section.id, "kind": "LINK", "title": "Vidéo", "url": "https://example.org/v"},
        )
        self.assertEqual(r.status_code, 201, r.content)
        r = c.post(
            "/api/course-resources/",
            {"section": section.id, "kind": "LINK", "title": "X", "url": "javascript:alert(1)"},
        )
        self.assertEqual(r.status_code, 400)
        r = c.post(
            "/api/course-resources/", {"section": section.id, "kind": "PAGE", "title": "Cours", "body": "Le théorème…"}
        )
        self.assertEqual(r.status_code, 201)
        upload = SimpleUploadedFile("cours.docx", docx_bytes())
        r = c.post(
            "/api/course-resources/",
            {"section": section.id, "kind": "FILE", "title": "Polycopié", "file": upload},
            format="multipart",
        )
        self.assertEqual(r.status_code, 201, r.content)
        res = Resource.objects.get(title="Polycopié")
        self.assertTrue(res.content_type.endswith("wordprocessingml.document"))
        self.assertNotIn("cours", res.file.name.rsplit("/", 1)[-1])
        self.assertEqual(list(section.resources.values_list("position", flat=True)), [1, 2, 3])
        self.assertTrue(Notification.objects.filter(recipient=self.eleve, title="Nouveau contenu : Polycopié").exists())

    def test_rejects_fake_office_file_and_exe(self):
        _, section = self.make_course()
        c = self.as_(self.prof_user)
        for name, content in [
            ("faux.docx", b"PK\x03\x04garbage"),
            ("virus.pdf", b"MZ\x90\x00"),
            ("cours.pdf", docx_bytes()),
        ]:
            r = c.post(
                "/api/course-resources/",
                {"section": section.id, "kind": "FILE", "title": "X", "file": SimpleUploadedFile(name, content)},
                format="multipart",
            )
            self.assertEqual(r.status_code, 400, name)

    def test_download_rights_and_audit(self):
        course, section = self.make_course()
        self.as_(self.prof_user).post(
            "/api/course-resources/",
            {"section": section.id, "kind": "FILE", "title": "Fiche", "file": SimpleUploadedFile("fiche.pdf", PDF)},
            format="multipart",
        )
        res = Resource.objects.get()
        r = self.as_(self.eleve).get(f"/api/course-resources/{res.id}/download/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), PDF)
        self.assertIn("inline", r["Content-Disposition"])
        self.assertEqual(self.as_(self.eleve_b).get(f"/api/course-resources/{res.id}/download/").status_code, 404)
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.DOWNLOAD, user=self.eleve).exists())
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.ACCESS_DENIED, user=self.eleve_b).exists())

    def test_deleting_section_removes_files(self):
        course, section = self.make_course()
        self.as_(self.prof_user).post(
            "/api/course-resources/",
            {"section": section.id, "kind": "FILE", "title": "Fiche", "file": SimpleUploadedFile("fiche.pdf", PDF)},
            format="multipart",
        )
        res = Resource.objects.get()
        storage, name = res.file.storage, res.file.name
        self.assertTrue(storage.exists(name))
        self.assertEqual(self.as_(self.prof_user).delete(f"/api/course-sections/{section.id}/").status_code, 204)
        self.assertFalse(storage.exists(name))

    def test_move_resource(self):
        _, section = self.make_course()
        a = Resource.objects.create(section=section, kind="PAGE", title="A", body="x", position=1)
        b = Resource.objects.create(section=section, kind="PAGE", title="B", body="x", position=2)
        r = self.as_(self.prof_user).post(f"/api/course-resources/{b.id}/move/", {"direction": "up"})
        self.assertEqual(r.status_code, 204)
        self.assertEqual(list(section.resources.order_by("position").values_list("title", flat=True)), ["B", "A"])
        self.assertEqual(
            self.as_(self.eleve).post(f"/api/course-resources/{a.id}/move/", {"direction": "up"}).status_code, 403
        )

    # --- Progression ---

    def test_student_completion_and_progress(self):
        course, section = self.make_course()
        a = Resource.objects.create(section=section, kind="PAGE", title="A", body="x")
        Resource.objects.create(section=section, kind="PAGE", title="B", body="x")
        r = self.as_(self.eleve).post(f"/api/course-resources/{a.id}/complete/", {"done": True}, format="json")
        self.assertEqual(r.data["progress"], {"done": 1, "total": 2, "percent": 50})
        data = self.as_(self.eleve).get("/api/courses/").data["results"][0]
        self.assertEqual(data["progress"]["percent"], 50)
        detail = self.as_(self.eleve).get(f"/api/courses/{course.id}/").data
        self.assertEqual([r["completed"] for r in detail["sections"][0]["resources"]], [True, False])
        progress = self.as_(self.prof_user).get(f"/api/courses/{course.id}/progress/").data
        self.assertEqual(progress["students"][0]["percent"], 50)
        self.assertEqual(self.as_(self.eleve).get(f"/api/courses/{course.id}/progress/").status_code, 403)
        self.as_(self.eleve).post(f"/api/course-resources/{a.id}/complete/", {"done": False}, format="json")
        self.assertFalse(Completion.objects.exists())
        self.assertEqual(self.as_(self.parent).post(f"/api/course-resources/{a.id}/complete/").status_code, 403)

    # --- Corrections après test ---

    def test_renamed_file_message_and_audit(self):
        _, section = self.make_course()
        r = self.as_(self.prof_user).post(
            "/api/course-resources/",
            {"section": section.id, "kind": "FILE", "title": "X", "file": SimpleUploadedFile("faux.pdf", b"bonjour")},
            format="multipart",
        )
        self.assertEqual(r.status_code, 400)
        self.assertIn("ne correspond pas à un vrai fichier .pdf", str(r.data["file"]))
        entry = AuditLog.objects.get(action=AuditAction.UPLOAD_REJECTED)
        self.assertEqual(entry.details["fichier"], "faux.pdf")

    def test_parent_sees_child_progress(self):
        course, section = self.make_course()
        a = Resource.objects.create(section=section, kind="PAGE", title="A", body="x")
        Resource.objects.create(section=section, kind="PAGE", title="B", body="x")
        Completion.objects.create(resource=a, student=self.alice)
        data = self.as_(self.parent).get(f"/api/courses/{course.id}/").data
        self.assertEqual(data["children_progress"], [{"name": "Alice", "done": 1, "total": 2, "percent": 50}])
        self.assertIsNone(self.as_(self.eleve).get(f"/api/courses/{course.id}/").data["children_progress"])

    def test_move_is_logged_and_hidden_resource_notification_withdrawn(self):
        course, section = self.make_course()
        r = self.as_(self.prof_user).post(
            "/api/course-resources/", {"section": section.id, "kind": "PAGE", "title": "Wiki", "body": "x"}
        )
        rid = r.data["id"]
        self.assertTrue(Notification.objects.filter(recipient=self.eleve, title="Nouveau contenu : Wiki").exists())
        self.as_(self.prof_user).post(f"/api/course-resources/{rid}/move/", {"direction": "down"})
        self.assertTrue(AuditLog.objects.filter(action=AuditAction.UPDATE, details__action="déplacement").exists())
        self.as_(self.prof_user).patch(f"/api/course-resources/{rid}/", {"is_visible": False}, format="json")
        self.assertFalse(Notification.objects.filter(title="Nouveau contenu : Wiki").exists())
