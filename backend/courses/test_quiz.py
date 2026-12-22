from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.utils import timezone
from rest_framework.test import APITestCase

from academics.models import Grade, Subject
from accounts.models import Role, User
from notifications.models import Notification
from school.models import SchoolClass, SchoolYear, Student, Teacher

from .models import Attempt, Choice, Course, Question, Quiz, Section
from .quiz import normalize


class QuizTests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        def mk(name, role):
            return User.objects.create_user(name, password="x", role=role)

        cls.prof_user = mk("prof", Role.TEACHER)
        cls.prof2_user = mk("prof2", Role.TEACHER)
        cls.parent = mk("parent", Role.PARENT)
        cls.eleve = mk("eleve", Role.STUDENT)
        cls.eleve_b = mk("eleveb", Role.STUDENT)
        year = SchoolYear.objects.create(label="2026-2027", start_date=date(2026, 9, 1), end_date=date(2027, 7, 1))
        prof = Teacher.objects.create(user=cls.prof_user, staff_number="E1")
        prof2 = Teacher.objects.create(user=cls.prof2_user, staff_number="E2")
        class_a = SchoolClass.objects.create(name="6e A", level="6e", school_year=year)
        class_b = SchoolClass.objects.create(name="6e B", level="6e", school_year=year)
        class_a.teachers.add(prof, prof2)
        maths = Subject.objects.create(name="Mathématiques", code="MATH")
        cls.alice = Student.objects.create(
            registration_number="S1",
            first_name="Alice",
            last_name="K",
            birth_date=date(2014, 1, 1),
            sex="F",
            school_class=class_a,
            user=cls.eleve,
        )
        cls.alice.parents.add(cls.parent)
        Student.objects.create(
            registration_number="S2",
            first_name="Bob",
            last_name="T",
            birth_date=date(2014, 1, 1),
            sex="M",
            school_class=class_b,
            user=cls.eleve_b,
        )
        cls.course = Course.objects.create(
            school_class=class_a, subject=maths, teacher=prof, title="Maths", is_published=True
        )
        cls.section = Section.objects.create(course=cls.course, title="Ch 1", position=1)

    def as_(self, user):
        self.client.force_authenticate(user)
        return self.client

    def make_quiz(self, **extra):
        data = {"section": self.section.id, "title": "Quiz décimaux", "max_score": "20", **extra}
        r = self.as_(self.prof_user).post("/api/quizzes/", data, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        quiz = Quiz.objects.get(pk=r.data["id"])
        c = self.as_(self.prof_user)
        questions = [
            {
                "kind": "SINGLE",
                "text": "3,5 + 1,5 = ?",
                "points": "2",
                "choices": [{"text": "5", "is_correct": True}, {"text": "4", "is_correct": False}],
            },
            {
                "kind": "MULTIPLE",
                "text": "Nombres décimaux ?",
                "points": "2",
                "choices": [
                    {"text": "2,5", "is_correct": True},
                    {"text": "0,1", "is_correct": True},
                    {"text": "chat", "is_correct": False},
                ],
            },
            {"kind": "TRUE_FALSE", "text": "0,5 = 1/2", "points": "1", "answer": True},
            {"kind": "SHORT", "text": "Capitale de la France ?", "points": "1", "choices": [{"text": "Paris"}]},
        ]
        for q in questions:
            r = c.post("/api/quiz-questions/", {"quiz": quiz.id, **q}, format="json")
            self.assertEqual(r.status_code, 201, r.content)
        return quiz

    def answers(self, quiz, perfect=True):
        q = {x.kind: x for x in quiz.questions.prefetch_related("choices")}
        right = lambda kind: [c.id for c in q[kind].choices.all() if c.is_correct]  # noqa: E731
        wrong = lambda kind: [c.id for c in q[kind].choices.all() if not c.is_correct]  # noqa: E731
        if perfect:
            return {
                str(q["SINGLE"].id): right("SINGLE"),
                str(q["MULTIPLE"].id): right("MULTIPLE"),
                str(q["TRUE_FALSE"].id): right("TRUE_FALSE"),
                str(q["SHORT"].id): "  paris ",
            }
        return {
            str(q["SINGLE"].id): wrong("SINGLE"),
            str(q["MULTIPLE"].id): right("MULTIPLE")[:1],  # moitié des bonnes cases
            str(q["TRUE_FALSE"].id): wrong("TRUE_FALSE"),
            str(q["SHORT"].id): "Lyon",
        }

    def start(self, quiz, user=None):
        return self.as_(user or self.eleve).post(f"/api/quizzes/{quiz.id}/start/")

    def test_normalize(self):
        self.assertEqual(normalize("  Éléphant  Rose "), "elephant rose")

    def test_question_validation(self):
        quiz = self.make_quiz()
        c = self.as_(self.prof_user)
        bad = [
            {"kind": "SINGLE", "text": "x", "choices": [{"text": "a", "is_correct": True}]},
            {
                "kind": "SINGLE",
                "text": "x",
                "choices": [{"text": "a", "is_correct": True}, {"text": "b", "is_correct": True}],
            },
            {"kind": "MULTIPLE", "text": "x", "choices": [{"text": "a"}, {"text": "b"}]},
            {"kind": "TRUE_FALSE", "text": "x"},
            {"kind": "SHORT", "text": "x", "choices": []},
        ]
        for q in bad:
            self.assertEqual(c.post("/api/quiz-questions/", {"quiz": quiz.id, **q}, format="json").status_code, 400, q)

    def test_student_never_sees_answers_before_submitting(self):
        quiz = self.make_quiz()
        r = self.start(quiz)
        self.assertEqual(r.status_code, 201)
        body = str(r.data)
        self.assertNotIn("is_correct", body)
        self.assertNotIn("correct", body)
        self.assertNotIn("Paris", body)
        self.assertEqual(self.as_(self.eleve).get(f"/api/quizzes/{quiz.id}/questions/").status_code, 403)
        self.assertEqual(self.as_(self.eleve).get("/api/quiz-questions/").data["count"], 0)

    def test_perfect_attempt_scores_20_and_reports_grade(self):
        quiz = self.make_quiz(counts_in_grades=True, term=1)
        attempt_id = self.start(quiz).data["id"]
        r = self.as_(self.eleve).post(
            f"/api/quiz-attempts/{attempt_id}/submit/", {"answers": self.answers(quiz)}, format="json"
        )
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(Decimal(r.data["score"]), Decimal("20"))
        self.assertIn("correct", r.data["questions"][0])
        self.assertEqual(Grade.objects.get(evaluation=quiz.evaluation, student=self.alice).score, Decimal("20"))

    def test_partial_and_wrong_answers(self):
        quiz = self.make_quiz(max_attempts=0)
        attempt_id = self.start(quiz).data["id"]
        r = self.as_(self.eleve).post(
            f"/api/quiz-attempts/{attempt_id}/submit/", {"answers": self.answers(quiz, perfect=False)}, format="json"
        )
        # 0 + 1 (moitié de 2) + 0 + 0 = 1 point sur 6 -> 3,33/20
        self.assertEqual(Decimal(r.data["points"]), Decimal("1"))
        self.assertEqual(Decimal(r.data["score"]), Decimal("3.33"))

    def test_partial_points_not_rounded_before_scaling(self):
        # 1/3 de 1 pt + 1 pt sur 2 pts au total : 1,333… / 2 × 20 = 13,33 (et non 13,30 avec 0,33 arrondi).
        quiz = Quiz.objects.create(section=self.section, title="Arrondi", is_visible=True)
        multi = Question.objects.create(quiz=quiz, kind=Question.Kind.MULTIPLE, text="m", points=1, position=1)
        goods = [Choice.objects.create(question=multi, text=t, is_correct=True) for t in "abc"]
        single = Question.objects.create(quiz=quiz, kind=Question.Kind.SINGLE, text="s", points=1, position=2)
        ok = Choice.objects.create(question=single, text="ok", is_correct=True)
        Choice.objects.create(question=single, text="non")
        attempt_id = self.start(quiz).data["id"]
        answers = {str(multi.id): [goods[0].id], str(single.id): ok.id}
        r = self.as_(self.eleve).post(f"/api/quiz-attempts/{attempt_id}/submit/", {"answers": answers}, format="json")
        self.assertEqual(Decimal(r.data["score"]), Decimal("13.33"))
        self.assertEqual(Decimal(r.data["points"]), Decimal("1.33"))

    def test_attempt_limit_and_resume(self):
        quiz = self.make_quiz(max_attempts=1)
        first = self.start(quiz).data["id"]
        self.assertEqual(self.start(quiz).data["id"], first)  # reprise de la tentative en cours
        self.as_(self.eleve).post(f"/api/quiz-attempts/{first}/submit/", {"answers": {}}, format="json")
        r = self.start(quiz)
        self.assertEqual(r.status_code, 400)
        r = self.as_(self.eleve).post(f"/api/quiz-attempts/{first}/submit/", {"answers": {}}, format="json")
        self.assertEqual(r.status_code, 400)

    def test_best_attempt_kept_in_gradebook(self):
        quiz = self.make_quiz(max_attempts=2, counts_in_grades=True, term=1)
        a1 = self.start(quiz).data["id"]
        self.as_(self.eleve).post(f"/api/quiz-attempts/{a1}/submit/", {"answers": self.answers(quiz)}, format="json")
        a2 = self.start(quiz).data["id"]
        self.as_(self.eleve).post(f"/api/quiz-attempts/{a2}/submit/", {"answers": {}}, format="json")
        self.assertEqual(Grade.objects.get(evaluation=quiz.evaluation).score, Decimal("20"))

    def test_time_limit_expires_attempt_with_saved_answers(self):
        quiz = self.make_quiz(time_limit_minutes=10)
        data = self.start(quiz).data
        self.assertIsNotNone(data["deadline"])
        self.as_(self.eleve).post(
            f"/api/quiz-attempts/{data['id']}/autosave/", {"answers": self.answers(quiz)}, format="json"
        )
        later = timezone.now() + timedelta(minutes=13)
        with mock.patch("django.utils.timezone.now", return_value=later):
            r = self.as_(self.eleve).post(f"/api/quiz-attempts/{data['id']}/submit/", {"answers": {}}, format="json")
        self.assertEqual(r.status_code, 400)
        attempt = Attempt.objects.get()
        self.assertTrue(attempt.expired)
        self.assertEqual(attempt.score, Decimal("20"))

    def test_closed_quiz_cannot_start(self):
        quiz = self.make_quiz(opens_at=(timezone.now() + timedelta(days=1)).isoformat())
        self.assertEqual(self.start(quiz).status_code, 400)

    def test_questions_locked_once_started(self):
        quiz = self.make_quiz()
        self.start(quiz)
        q = quiz.questions.first()
        r = self.as_(self.prof_user).patch(f"/api/quiz-questions/{q.id}/", {"text": "changé"}, format="json")
        self.assertEqual(r.status_code, 400)
        r = self.as_(self.prof_user).delete(f"/api/quiz-questions/{q.id}/")
        self.assertEqual(r.status_code, 400)

    def test_rights(self):
        quiz = self.make_quiz()
        r = self.as_(self.prof2_user).post(
            "/api/quiz-questions/",
            {"quiz": quiz.id, "kind": "TRUE_FALSE", "text": "x", "answer": True},
            format="json",
        )
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.start(quiz, self.eleve_b).status_code, 404)
        self.assertEqual(self.start(quiz, self.parent).status_code, 403)
        quiz.is_visible = False
        quiz.save()
        self.assertEqual(self.start(quiz).status_code, 404)

    def test_other_student_cannot_submit_attempt(self):
        quiz = self.make_quiz()
        attempt_id = self.start(quiz).data["id"]
        r = self.as_(self.eleve_b).post(f"/api/quiz-attempts/{attempt_id}/submit/", {"answers": {}}, format="json")
        self.assertEqual(r.status_code, 404)

    def test_results_parent_view_progress_and_publication_notification(self):
        quiz = self.make_quiz(is_visible=False)
        self.as_(self.prof_user).patch(f"/api/quizzes/{quiz.id}/", {"is_visible": True}, format="json")
        self.assertTrue(
            Notification.objects.filter(recipient=self.eleve, title="Nouveau quiz : Quiz décimaux").exists()
        )
        attempt_id = self.start(quiz).data["id"]
        self.as_(self.eleve).post(
            f"/api/quiz-attempts/{attempt_id}/submit/", {"answers": self.answers(quiz)}, format="json"
        )
        rows = self.as_(self.prof_user).get(f"/api/quizzes/{quiz.id}/results/").data["students"]
        self.assertEqual(Decimal(rows[0]["best_score"]), Decimal("20"))
        self.assertEqual(self.as_(self.parent).get("/api/quiz-attempts/").data["count"], 1)
        progress = self.as_(self.eleve).get(f"/api/courses/{self.course.id}/").data["progress"]
        self.assertEqual(progress["done"], 1)
        state = self.as_(self.eleve).get(f"/api/quizzes/{quiz.id}/").data["my_state"]
        self.assertEqual((state["attempts_left"], Decimal(state["best_score"])), (0, Decimal("20")))

    def test_hidden_answers_when_disabled(self):
        quiz = self.make_quiz(show_answers=False)
        attempt_id = self.start(quiz).data["id"]
        r = self.as_(self.eleve).post(f"/api/quiz-attempts/{attempt_id}/submit/", {"answers": {}}, format="json")
        self.assertNotIn("correct", r.data["questions"][0])
        self.assertEqual(Question.objects.count(), 4)
