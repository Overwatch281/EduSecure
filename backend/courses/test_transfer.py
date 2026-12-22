import io
import json
import zipfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from academics.models import Subject

from . import test_assignments
from .models import Assignment, Badge, Choice, Course, Question, Quiz, Resource, Section, Submission
from .tests import MEDIA, PDF


@override_settings(MEDIA_ROOT=MEDIA)
class TransferTests(APITestCase):
    setUpTestData = classmethod(test_assignments.AssignmentTests.setUpTestData.__func__)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def setUp(self):
        Resource.objects.create(section=self.section, kind=Resource.Kind.PAGE, title="Leçon", body="Texte")
        Resource.objects.create(section=self.section, kind=Resource.Kind.LINK, title="Site", url="https://example.org")
        self.as_(self.prof_user).post(
            "/api/course-resources/",
            {
                "section": self.section.id,
                "kind": "FILE",
                "title": "Fiche",
                "file": SimpleUploadedFile("fiche.pdf", PDF),
            },
            format="multipart",
        )
        a = Assignment.objects.create(
            section=self.section, title="D1", instructions="Faire", due_at=timezone.now() + timedelta(days=3)
        )
        Submission.objects.create(
            assignment=a, student=self.alice, text="secret de l'élève", submitted_at=timezone.now()
        )
        quiz = Quiz.objects.create(section=self.section, title="Q1", is_visible=True)
        q = Question.objects.create(quiz=quiz, kind=Question.Kind.SINGLE, text="2+2 ?", points=1, position=1)
        Choice.objects.create(question=q, text="4", is_correct=True)
        Choice.objects.create(question=q, text="5")
        tf = Question.objects.create(quiz=quiz, kind=Question.Kind.TRUE_FALSE, text="0,5 = 1/2", points=1, position=2)
        Choice.objects.create(question=tf, text="Vrai", is_correct=True)
        Choice.objects.create(question=tf, text="Faux")
        Badge.objects.create(course=self.course, name="Bravo")
        maths6b = Subject.objects.create(name="Maths bis", code="MB")
        self.target = Course.objects.create(
            school_class=self.course.school_class, subject=maths6b, teacher=self.prof, title="Cible"
        )

    def export(self):
        r = self.as_(self.prof_user).get(f"/api/courses/{self.course.id}/export/")
        self.assertEqual(r.status_code, 200, getattr(r, "data", None))
        self.assertIn("filename*=UTF-8''cours-Maths.zip", r["Content-Disposition"])
        return r.content

    def test_export_contains_content_but_no_student_data(self):
        data = self.export()
        archive = zipfile.ZipFile(io.BytesIO(data))
        manifest = json.loads(archive.read("manifest.json"))
        self.assertEqual(manifest["format"], "edusecure-course")
        kinds = [r["kind"] for r in manifest["sections"][0]["resources"]]
        self.assertEqual(sorted(kinds), ["FILE", "LINK", "PAGE"])
        self.assertIn("files/1.pdf", archive.namelist())
        self.assertNotIn("secret", data.decode("latin-1"))
        self.assertEqual(self.as_(self.eleve).get(f"/api/courses/{self.course.id}/export/").status_code, 403)

    def test_round_trip_import(self):
        data = self.export()
        r = self.as_(self.prof_user).post(
            f"/api/courses/{self.target.id}/import/",
            {"archive": SimpleUploadedFile("cours.zip", data, content_type="application/zip")},
            format="multipart",
        )
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(r.data["resources"], 3)
        self.assertEqual(r.data["questions"], 2)
        section = Section.objects.get(course=self.target)
        res = section.resources.get(kind=Resource.Kind.FILE)
        self.assertTrue(res.file.storage.exists(res.file.name))
        self.assertNotEqual(res.file.name, self.course.sections.get().resources.get(kind="FILE").file.name)
        # Devoirs et quiz importés masqués, sans lien avec le bulletin.
        self.assertFalse(Assignment.objects.get(section=section).is_visible)
        quiz = Quiz.objects.get(section=section)
        self.assertFalse(quiz.is_visible)
        single, tf = quiz.questions.order_by("position")
        self.assertEqual(single.choices.filter(is_correct=True).get().text, "4")
        self.assertEqual(tf.choices.filter(is_correct=True).get().text, "Vrai")
        self.assertTrue(self.target.badges.filter(name="Bravo").exists())

    def test_copy_from_other_course(self):
        r = self.as_(self.prof_user).post(f"/api/courses/{self.target.id}/copy-from/", {"source": self.course.id})
        self.assertEqual(r.status_code, 201, r.content)
        self.assertEqual(self.target.sections.count(), 1)
        r = self.as_(self.prof2_user).post(f"/api/courses/{self.target.id}/copy-from/", {"source": self.course.id})
        self.assertEqual(r.status_code, 403)

    def _zip(self, manifest, extra=None):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as z:
            z.writestr("manifest.json", json.dumps(manifest))
            for name, content in (extra or {}).items():
                z.writestr(name, content)
        return SimpleUploadedFile("x.zip", buf.getvalue(), content_type="application/zip")

    def post(self, upload):
        return self.as_(self.prof_user).post(
            f"/api/courses/{self.target.id}/import/", {"archive": upload}, format="multipart"
        )

    def test_rejects_bad_archives_and_rolls_back(self):
        self.assertEqual(self.post(SimpleUploadedFile("x.zip", b"pas un zip")).status_code, 400)
        self.assertEqual(self.post(self._zip({"format": "autre"})).status_code, 400)
        base = {"format": "edusecure-course", "version": 1}
        # Lien javascript:, fichier exécutable renommé, fichier hors de files/ : tout est refusé.
        bad_link = {
            **base,
            "sections": [{"title": "S", "resources": [{"kind": "LINK", "title": "x", "url": "javascript:alert(1)"}]}],
        }
        self.assertEqual(self.post(self._zip(bad_link)).status_code, 400)
        renamed = {
            **base,
            "sections": [
                {
                    "title": "S",
                    "resources": [{"kind": "FILE", "title": "x", "file": "files/1.pdf", "original_name": "a.pdf"}],
                }
            ],
        }
        r = self.post(self._zip(renamed, {"files/1.pdf": b"MZ\x90\x00 programme"}))
        self.assertEqual(r.status_code, 400)
        declared = {**renamed, "sections": [{**renamed["sections"][0]}]}
        declared["sections"][0]["resources"] = [
            {"kind": "FILE", "title": "x", "file": "files/1.exe", "original_name": "programme.exe"}
        ]
        r = self.post(self._zip(declared, {"files/1.exe": b"MZ\x90\x00 programme"}))
        self.assertEqual(r.status_code, 400)
        self.assertIn("Type de fichier refusé", str(r.content, "utf-8"))
        traversal = {
            **base,
            "sections": [{"title": "S", "resources": [{"kind": "FILE", "title": "x", "file": "../manifest.json"}]}],
        }
        self.assertEqual(self.post(self._zip(traversal)).status_code, 400)
        # Une erreur au milieu annule tout l'import.
        partial = {**base, "sections": [{"title": "OK"}, {"title": ""}]}
        self.assertEqual(self.post(self._zip(partial)).status_code, 400)
        self.assertEqual(self.target.sections.count(), 0)
        bad_question = {
            **base,
            "sections": [
                {
                    "title": "S",
                    "quizzes": [
                        {
                            "title": "Q",
                            "questions": [
                                {"kind": "SINGLE", "text": "?", "choices": [{"text": "a", "is_correct": True}]}
                            ],
                        }
                    ],
                }
            ],
        }
        self.assertEqual(self.post(self._zip(bad_question)).status_code, 400)
        self.assertEqual(Quiz.objects.filter(section__course=self.target).count(), 0)
