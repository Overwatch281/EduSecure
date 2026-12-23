"""Tableau de bord adapté au rôle de l'utilisateur connecté."""

from datetime import timedelta

from django.db.models import Avg, Count, F, Q
from django.utils import timezone
from rest_framework.response import Response
from rest_framework.views import APIView

from academics.models import Absence, Evaluation, Grade
from accounts.models import Role
from accounts.permissions import has_role
from audit.models import AuditAction, AuditLog
from documents.models import Document
from notifications.models import Notification
from notifications.serializers import AnnouncementSerializer
from notifications.services import grade_result, visible_announcements
from school.models import Enrollment, Student
from school.views import visible_classes, visible_students
from timetable.models import TimeSlot


def _slot(slot):
    return {
        "id": slot.id,
        "weekday": slot.weekday,
        "weekday_label": slot.get_weekday_display(),
        "start_time": slot.start_time.strftime("%H:%M"),
        "end_time": slot.end_time.strftime("%H:%M"),
        "subject": slot.subject.name,
        "class_name": slot.school_class.name,
        "room": slot.room,
    }


def _next_slot(slots, now):
    """Prochain cours à partir de maintenant, sur la semaine (en revenant au lundi si besoin)."""
    weekday, current = now.isoweekday(), now.time()
    ordered = sorted(slots, key=lambda s: (s.weekday, s.start_time))
    for slot in ordered:
        if slot.weekday > weekday or (slot.weekday == weekday and slot.start_time >= current):
            return slot
    return ordered[0] if ordered else None


def subject_averages(grades):
    """Moyenne sur 20 par matière, pour le graphique du tableau de bord."""
    rows = (
        grades.filter(score__isnull=False)
        .values("evaluation__subject__name")
        .annotate(avg=Avg(F("score") * 20 / F("evaluation__max_score")), n=Count("id"))
        .order_by("evaluation__subject__name")
    )
    return [
        {"subject": r["evaluation__subject__name"], "average": round(float(r["avg"]), 2), "count": r["n"]} for r in rows
    ]


class DashboardView(APIView):
    def get(self, request):
        user = request.user
        now = timezone.localtime()
        data = {
            "role": user.role,
            "unread_notifications": Notification.objects.filter(recipient=user, is_read=False).count(),
            "announcements": AnnouncementSerializer(visible_announcements(user)[:3], many=True).data,
        }
        if has_role(user, Role.ADMIN, Role.DIRECTION):
            data.update(self._staff(now))
        elif user.role == Role.TEACHER:
            data.update(self._teacher(user, now))
        else:
            data.update(self._family(user, now))
        return Response(data)

    def _staff(self, now):
        since_day, since_month = now - timedelta(days=1), now - timedelta(days=30)
        average = Grade.objects.filter(score__isnull=False).aggregate(
            avg=Avg(F("score") * 20 / F("evaluation__max_score"))
        )["avg"]
        return {
            "students_total": Student.objects.filter(is_active=True).count(),
            "enrollments_pending": Enrollment.objects.filter(status=Enrollment.Status.PENDING).count(),
            "enrollments_recent": Enrollment.objects.filter(enrolled_on__gte=since_month.date()).count(),
            "absences_unjustified_30d": Absence.objects.filter(
                is_justified=False, kind=Absence.Kind.ABSENCE, date__gte=since_month.date()
            ).count(),
            "overall_average": round(float(average), 2) if average is not None else None,
            "subject_averages": subject_averages(Grade.objects.all()),
            "security_alerts": {
                "failed_logins_24h": AuditLog.objects.filter(
                    action=AuditAction.LOGIN_FAILED, timestamp__gte=since_day
                ).count(),
                "access_denied_24h": AuditLog.objects.filter(
                    action=AuditAction.ACCESS_DENIED, timestamp__gte=since_day
                ).count(),
            },
        }

    def _teacher(self, user, now):
        slots = list(TimeSlot.objects.filter(teacher__user=user).select_related("subject", "school_class"))
        classes = visible_classes(user)
        to_grade = (
            Evaluation.objects.filter(school_class__in=classes)
            .annotate(
                graded=Count("grades", distinct=True),
                students=Count(
                    "school_class__students", filter=Q(school_class__students__is_active=True), distinct=True
                ),
            )
            .filter(graded__lt=F("students"))
            .select_related("subject", "school_class")[:10]
        )
        return {
            "today": [_slot(s) for s in slots if s.weekday == now.isoweekday()],
            "classes_count": classes.count(),
            "evaluations_count": Evaluation.objects.filter(school_class__in=classes).count(),
            "to_grade": [
                {
                    "id": e.id,
                    "title": e.title,
                    "subject": e.subject.name,
                    "class_name": e.school_class.name,
                    "missing": e.students - e.graded,
                }
                for e in to_grade
            ],
            "absences_today": Absence.objects.filter(recorded_by=user, date=now.date()).count(),
            "subject_averages": subject_averages(Grade.objects.filter(evaluation__school_class__in=classes)),
        }

    def _family(self, user, now):
        children = []
        for student in visible_students(user).filter(is_active=True):
            slots = (
                list(
                    TimeSlot.objects.filter(school_class_id=student.school_class_id).select_related(
                        "subject", "school_class"
                    )
                )
                if student.school_class_id
                else []
            )
            next_slot = _next_slot(slots, now)
            grades = (
                Grade.objects.filter(student=student)
                .select_related("evaluation__subject")
                .order_by("-evaluation__date", "-id")[:5]
            )
            docs = Document.objects.filter(student=student).filter(Q(visible_to_family=True) | Q(uploaded_by=user))
            children.append(
                {
                    "id": student.id,
                    "name": str(student),
                    "class_name": student.school_class.name if student.school_class_id else None,
                    "next_slot": _slot(next_slot) if next_slot else None,
                    "latest_grades": [
                        {
                            "subject": g.evaluation.subject.name,
                            "title": g.evaluation.title,
                            "result": grade_result(g),
                            "date": g.evaluation.date,
                        }
                        for g in grades
                    ],
                    "absences_unjustified": Absence.objects.filter(
                        student=student, is_justified=False, kind=Absence.Kind.ABSENCE
                    ).count(),
                    "documents": docs.count(),
                }
            )
        return {"children": children}
