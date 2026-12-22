"""Correction automatique des quiz et règles d'ouverture."""

import random
import unicodedata
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from academics.models import Grade

from .models import Attempt, Question

# Délai de grâce après la fin du temps imparti (latence réseau, envoi automatique).
GRACE = timedelta(seconds=90)


def normalize(text: str) -> str:
    """Comparaison des réponses courtes sans casse, accents ni espaces superflus."""
    text = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode()
    return " ".join(text.lower().replace(",", ".").split())


def question_points(question: Question, answer) -> Decimal:
    choices = list(question.choices.all())
    if question.kind == Question.Kind.SHORT:
        accepted = {normalize(c.text) for c in choices}
        return question.points if isinstance(answer, str) and normalize(answer) in accepted else Decimal(0)
    selected = {int(a) for a in (answer if isinstance(answer, list) else [answer]) if str(a).isdigit()}
    correct = {c.id for c in choices if c.is_correct}
    valid = {c.id for c in choices}
    selected &= valid
    if question.kind == Question.Kind.MULTIPLE:
        # Points partiels : bonnes cases cochées moins mauvaises cases cochées, jamais négatif.
        if not correct:
            return Decimal(0)
        good = len(selected & correct)
        bad = len(selected - correct)
        ratio = Decimal(max(0, good - bad)) / Decimal(len(correct))
        # Pas d'arrondi ici : la note finale est calculée sur la valeur exacte (4,333… pts sur 5 = 17,33/20).
        return question.points * ratio
    return question.points if len(selected) == 1 and selected <= correct else Decimal(0)


def grade_attempt(attempt: Attempt, answers: dict) -> Attempt:
    questions = {q.id: q for q in attempt.quiz.questions.prefetch_related("choices")}
    total = Decimal(0)
    earned = Decimal(0)
    clean = {}
    for qid in attempt.question_order:
        question = questions.get(qid)
        if question is None:
            continue
        answer = answers.get(str(qid))
        clean[str(qid)] = answer
        total += question.points
        earned += question_points(question, answer)
    attempt.answers = clean
    attempt.points = earned.quantize(Decimal("0.01"), ROUND_HALF_UP)
    attempt.max_points = total
    scale = attempt.quiz.max_score
    attempt.score = (earned / total * scale).quantize(Decimal("0.01"), ROUND_HALF_UP) if total else Decimal(0)
    attempt.submitted_at = timezone.now()
    attempt.save()
    return attempt


def is_open(quiz, now=None) -> bool:
    now = now or timezone.now()
    return (quiz.opens_at is None or now >= quiz.opens_at) and (quiz.closes_at is None or now <= quiz.closes_at)


def attempts_left(quiz, student):
    if quiz.max_attempts == 0:
        return None
    used = quiz.attempts.filter(student=student).count()
    return max(0, quiz.max_attempts - used)


def start_attempt(quiz, student) -> Attempt:
    now = timezone.now()
    question_ids = list(quiz.questions.values_list("id", flat=True))
    if quiz.shuffle_questions:
        random.shuffle(question_ids)
    deadline = None
    if quiz.time_limit_minutes:
        deadline = now + timedelta(minutes=quiz.time_limit_minutes)
    if quiz.closes_at and (deadline is None or quiz.closes_at < deadline):
        deadline = quiz.closes_at
    return Attempt.objects.create(
        quiz=quiz, student=student, started_at=now, deadline=deadline, question_order=question_ids
    )


def is_expired(attempt, now=None) -> bool:
    now = now or timezone.now()
    return attempt.deadline is not None and now > attempt.deadline + GRACE


def best_attempt(quiz, student):
    return quiz.attempts.filter(student=student, submitted_at__isnull=False).order_by("-score", "submitted_at").first()


def sync_grade(quiz, student):
    """Reporte la meilleure tentative dans le carnet de notes si le quiz compte."""
    if quiz.evaluation_id is None:
        return
    best = best_attempt(quiz, student)
    if best is None:
        return
    grade = Grade.objects.filter(evaluation=quiz.evaluation, student=student).first()
    if grade is None or grade.score != best.score:
        Grade.objects.update_or_create(
            evaluation=quiz.evaluation, student=student, defaults={"score": best.score, "is_absent": False}
        )
