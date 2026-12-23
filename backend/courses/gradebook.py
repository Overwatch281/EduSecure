"""Carnet de notes d'un cours (devoirs et quiz) et calendrier des échéances."""

import csv
import io
from datetime import date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.http import HttpResponse
from django.utils import timezone
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from academics.models import Evaluation
from accounts.models import Role
from school.views import visible_classes, visible_students

from .access import is_staff
from .models import Assignment, Attempt, Quiz, Submission

TWO = Decimal("0.01")


def _activities(course):
    """Devoirs puis quiz, dans l'ordre des chapitres."""
    items = []
    for a in Assignment.objects.filter(section__course=course).select_related("section", "evaluation"):
        items.append((a.section.position, 0, a.position, a.id, "devoir", a))
    for q in Quiz.objects.filter(section__course=course).select_related("section", "evaluation"):
        items.append((q.section.position, 1, q.position, q.id, "quiz", q))
    items.sort(key=lambda t: t[:4])
    return [(kind, obj) for *_, kind, obj in items]


def build_gradebook(course):
    from .serializers import course_progress

    activities = _activities(course)
    students = list(course.school_class.students.filter(is_active=True).order_by("last_name", "first_name"))
    assignment_ids = [o.id for k, o in activities if k == "devoir"]
    quiz_ids = [o.id for k, o in activities if k == "quiz"]
    submissions = {
        (s.assignment_id, s.student_id): s
        for s in Submission.objects.filter(assignment_id__in=assignment_ids, student__in=students)
    }
    best = {}
    for att in Attempt.objects.filter(quiz_id__in=quiz_ids, student__in=students, submitted_at__isnull=False):
        key = (att.quiz_id, att.student_id)
        if att.score is not None and (key not in best or att.score > best[key].score):
            best[key] = att
    attempted = {
        (a.quiz_id, a.student_id)
        for a in Attempt.objects.filter(quiz_id__in=quiz_ids, student__in=students).only("quiz_id", "student_id")
    }

    columns = [
        {
            "key": f"{kind}-{obj.id}",
            "kind": kind,
            "id": obj.id,
            "title": obj.title,
            "max_score": obj.max_score,
            "in_grades": obj.evaluation_id is not None,
            "coefficient": obj.evaluation.coefficient if obj.evaluation_id else Decimal(1),
            "is_visible": obj.is_visible,
        }
        for kind, obj in activities
    ]
    rows = []
    for student in students:
        cells, normalized = [], []
        for kind, obj in activities:
            if kind == "devoir":
                sub = submissions.get((obj.id, student.id))
                if sub is None:
                    cell = {"score": None, "status": "non rendu"}
                elif sub.score is None:
                    cell = {"score": None, "status": "à corriger"}
                else:
                    cell = {"score": sub.score, "status": "noté"}
            else:
                att = best.get((obj.id, student.id))
                if att is not None:
                    cell = {"score": att.score, "status": "noté"}
                else:
                    started = (obj.id, student.id) in attempted
                    cell = {"score": None, "status": "en cours" if started else "non fait"}
            if cell["score"] is not None and obj.max_score:
                weight = obj.evaluation.coefficient if obj.evaluation_id else Decimal(1)
                normalized.append((Decimal(cell["score"]) / obj.max_score * 20, weight))
            cells.append(cell)
        total_weight = sum(w for _, w in normalized)
        average = (
            (sum(v * w for v, w in normalized) / total_weight).quantize(TWO, ROUND_HALF_UP) if total_weight else None
        )
        rows.append(
            {
                "student": student.id,
                "name": f"{student.last_name} {student.first_name}",
                "cells": cells,
                "average": average,
                "progress": course_progress(course, student)["percent"],
            }
        )
    return {"course": course.id, "columns": columns, "rows": rows}


def _safe(value) -> str:
    """Neutralise les formules dans un tableur (=, +, -, @ en début de cellule)."""
    text = "" if value is None else str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def _fr(value) -> str:
    return "" if value is None else f"{Decimal(value).normalize():f}".replace(".", ",")


def gradebook_csv(course, data) -> HttpResponse:
    buffer = io.StringIO()
    writer = csv.writer(buffer, delimiter=";")
    writer.writerow(
        ["Élève"]
        + [
            _safe(f"{c['title']} ({'devoir' if c['kind'] == 'devoir' else 'quiz'}, /{_fr(c['max_score'])})")
            for c in data["columns"]
        ]
        + ["Moyenne /20", "Progression %"]
    )
    for row in data["rows"]:
        values = [_fr(c["score"]) if c["score"] is not None else c["status"] for c in row["cells"]]
        writer.writerow([_safe(row["name"])] + values + [_fr(row["average"]), row["progress"]])
    response = HttpResponse("\ufeff" + buffer.getvalue(), content_type="text/csv; charset=utf-8")
    name = f"carnet-{course.school_class.name}-{course.subject.code or course.id}".replace(" ", "-")
    response["Content-Disposition"] = attachment(name, "csv")
    response["Cache-Control"] = "private, no-store"
    return response


# --- Calendrier -------------------------------------------------------------------------------------------------


def attachment(name, extension):
    from .transfer import attachment as header

    return header(name, extension)


def _parse(value: str | None, default: date) -> date:
    if not value:
        return default
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError({"detail": "Date invalide (AAAA-MM-JJ attendu)."}) from exc


def _who(user, students) -> str:
    """Pour un parent : le ou les prénoms des enfants concernés."""
    if user.role != Role.PARENT:
        return ""
    return ", ".join(s.first_name for s in students)


class CalendarView(APIView):
    """Échéances visibles par l'utilisateur : devoirs, quiz, évaluations de ses classes."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        from .views import visible_assignments, visible_quizzes

        user = request.user
        today = timezone.localdate()
        start = _parse(request.query_params.get("start"), today.replace(day=1))
        end = _parse(request.query_params.get("end"), start + timedelta(days=41))
        if end < start or (end - start).days > 92:
            raise ValidationError({"detail": "Période invalide (92 jours au plus)."})
        tz = timezone.get_current_timezone()
        lo = datetime.combine(start, time.min, tz)
        hi = datetime.combine(end, time.max, tz)
        family = user.role in (Role.STUDENT, Role.PARENT)
        students = list(visible_students(user)) if family else []
        events = []

        now = timezone.now()
        for a in visible_assignments(user).filter(due_at__range=(lo, hi)):
            course = a.section.course
            done = None
            concerned = [s for s in students if s.school_class_id == course.school_class_id]
            if family and concerned:
                ids = set(a.submissions.filter(student__in=concerned).values_list("student_id", flat=True))
                done = all(s.id in ids for s in concerned)
            events.append(
                {
                    "kind": "devoir",
                    "title": a.title,
                    "at": a.due_at,
                    "all_day": False,
                    "label": "À rendre",
                    "course": course.title,
                    "class_name": course.school_class.name,
                    "link": f"/cours/{course.id}/devoir/{a.id}",
                    "hidden": not (a.is_visible and course.is_published),
                    "done": done,
                    # Date passée sans retard accepté : le devoir ne peut plus être rendu.
                    "missed": done is False and a.due_at < now and not a.allow_late,
                    "who": _who(user, concerned),
                }
            )
        quizzes = visible_quizzes(user).select_related("section__course__school_class")
        for q in quizzes.filter(closes_at__range=(lo, hi)):
            course = q.section.course
            done = None
            concerned = [s for s in students if s.school_class_id == course.school_class_id]
            if family and concerned:
                ids = set(
                    q.attempts.filter(student__in=concerned, submitted_at__isnull=False).values_list(
                        "student_id", flat=True
                    )
                )
                done = all(s.id in ids for s in concerned)
            events.append(
                {
                    "kind": "quiz",
                    "title": q.title,
                    "at": q.closes_at,
                    "all_day": False,
                    "label": "Fin du quiz",
                    "course": course.title,
                    "class_name": course.school_class.name,
                    "link": f"/cours/{course.id}/quiz/{q.id}",
                    "hidden": not (q.is_visible and course.is_published),
                    "done": done,
                    "missed": done is False and q.closes_at < now,
                    "who": _who(user, concerned),
                }
            )
        for q in quizzes.filter(opens_at__range=(lo, hi)):
            course = q.section.course
            events.append(
                {
                    "kind": "quiz",
                    "title": q.title,
                    "at": q.opens_at,
                    "all_day": False,
                    "label": "Ouverture du quiz",
                    "missed": False,
                    "who": _who(user, [s for s in students if s.school_class_id == course.school_class_id]),
                    "course": course.title,
                    "class_name": course.school_class.name,
                    "link": f"/cours/{course.id}/quiz/{q.id}",
                    "hidden": not (q.is_visible and course.is_published),
                    "done": None,
                }
            )
        from .visio import visible_sessions

        for v in visible_sessions(user).filter(starts_at__range=(lo, hi)):
            course = v.course
            events.append(
                {
                    "kind": "visio",
                    "title": v.title,
                    "at": v.starts_at,
                    "all_day": False,
                    "label": "Classe virtuelle",
                    "course": course.title,
                    "class_name": course.school_class.name,
                    "link": f"/cours/{course.id}/visio",
                    "hidden": not (v.is_visible and course.is_published),
                    "done": None,
                    "missed": False,
                    "who": _who(user, [s for s in students if s.school_class_id == course.school_class_id]),
                }
            )
        evaluations = Evaluation.objects.filter(date__range=(start, end)).select_related("subject", "school_class")
        if not is_staff(user):
            evaluations = evaluations.filter(school_class__in=visible_classes(user))
        # Les évaluations créées par un devoir ou un quiz apparaissent déjà via leur échéance.
        evaluations = evaluations.filter(assignment__isnull=True, quiz__isnull=True)
        for e in evaluations:
            events.append(
                {
                    "kind": "evaluation",
                    "title": e.title,
                    "at": datetime.combine(e.date, time(8, 0), tz),
                    "all_day": True,
                    "label": "Évaluation",
                    "missed": False,
                    "who": _who(user, [s for s in students if s.school_class_id == e.school_class_id]),
                    "course": e.subject.name,
                    "class_name": e.school_class.name,
                    "link": "/notes" if family else "/evaluations",
                    "hidden": False,
                    "done": None,
                }
            )
        events.sort(key=lambda ev: (ev["at"], ev["title"]))
        return Response({"start": start, "end": end, "events": events})
