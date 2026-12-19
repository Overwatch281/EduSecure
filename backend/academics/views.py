from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal

from django.shortcuts import get_object_or_404
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from accounts.permissions import StaffWriteOthersRead, has_role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action
from school.views import visible_classes, visible_students

from .models import Absence, Evaluation, Grade, Subject, Term
from .permissions import TeacherOrStaffWrite
from .serializers import AbsenceSerializer, EvaluationSerializer, GradeSerializer, SubjectSerializer


def _int_param(request, name):
    value = request.query_params.get(name)
    return int(value) if value and value.isdigit() else None


class SubjectViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer
    permission_classes = [StaffWriteOthersRead]


class EvaluationViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = EvaluationSerializer
    permission_classes = [TeacherOrStaffWrite]
    teacher_can_delete = True

    def get_queryset(self):
        qs = Evaluation.objects.select_related("subject", "school_class").filter(
            school_class__in=visible_classes(self.request.user)
        )
        if (school_class := _int_param(self.request, "school_class")) is not None:
            qs = qs.filter(school_class_id=school_class)
        if (term := _int_param(self.request, "term")) is not None:
            qs = qs.filter(term=term)
        return qs

    def perform_create(self, serializer):
        teacher = getattr(self.request.user, "teacher_profile", None)
        instance = serializer.save(teacher=teacher)
        log_action(self.request, AuditAction.CREATE, target=instance)

    def perform_destroy(self, instance):
        if instance.grades.exists():
            raise PermissionDenied("Impossible de supprimer une évaluation qui a déjà des notes.")
        super().perform_destroy(instance)


class GradeViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = GradeSerializer
    permission_classes = [TeacherOrStaffWrite]

    def get_queryset(self):
        user = self.request.user
        qs = Grade.objects.select_related("evaluation__subject", "student")
        if has_role(user, Role.ADMIN, Role.DIRECTION):
            pass
        elif user.role == Role.TEACHER:
            qs = qs.filter(evaluation__school_class__in=visible_classes(user))
        else:
            qs = qs.filter(student__in=visible_students(user))
        if (student := _int_param(self.request, "student")) is not None:
            qs = qs.filter(student_id=student)
        if (evaluation := _int_param(self.request, "evaluation")) is not None:
            qs = qs.filter(evaluation_id=evaluation)
        if (term := _int_param(self.request, "term")) is not None:
            qs = qs.filter(evaluation__term=term)
        return qs


class AbsenceViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = AbsenceSerializer
    permission_classes = [TeacherOrStaffWrite]

    def get_queryset(self):
        qs = Absence.objects.select_related("student__school_class").filter(
            student__in=visible_students(self.request.user)
        )
        if (student := _int_param(self.request, "student")) is not None:
            qs = qs.filter(student_id=student)
        if (school_class := _int_param(self.request, "school_class")) is not None:
            qs = qs.filter(student__school_class_id=school_class)
        justified = self.request.query_params.get("justified")
        if justified in {"true", "false"}:
            qs = qs.filter(is_justified=justified == "true")
        return qs

    def perform_create(self, serializer):
        instance = serializer.save(recorded_by=self.request.user)
        log_action(self.request, AuditAction.CREATE, target=instance)


class ReportCardView(APIView):
    """Moyennes d'un élève par matière pour un trimestre, ramenées sur 20 et pondérées par les coefficients."""

    def get(self, request, student_id):
        student = get_object_or_404(visible_students(request.user), pk=student_id)
        term = _int_param(request, "term")
        if term not in Term.values:
            return Response({"detail": "Paramètre term attendu : 1, 2 ou 3."}, status=400)

        grades = Grade.objects.filter(student=student, evaluation__term=term, score__isnull=False).select_related(
            "evaluation__subject"
        )

        per_subject = defaultdict(lambda: [Decimal(0), Decimal(0)])  # somme pondérée, somme des coefficients
        for grade in grades:
            ev = grade.evaluation
            on_twenty = grade.score * Decimal(20) / ev.max_score
            per_subject[ev.subject.name][0] += on_twenty * ev.coefficient
            per_subject[ev.subject.name][1] += ev.coefficient

        def rounded(value):
            return str(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

        subjects = [
            {"subject": name, "average": rounded(total / coef)} for name, (total, coef) in sorted(per_subject.items())
        ]
        overall = None
        if subjects:
            overall = rounded(sum(Decimal(s["average"]) for s in subjects) / len(subjects))

        absences = Absence.objects.filter(student=student)
        return Response(
            {
                "student": student.id,
                "student_name": str(student),
                "term": term,
                "subjects": subjects,
                "overall_average": overall,
                "absences": absences.filter(kind=Absence.Kind.ABSENCE).count(),
                "unjustified_absences": absences.filter(kind=Absence.Kind.ABSENCE, is_justified=False).count(),
                "lates": absences.filter(kind=Absence.Kind.LATE).count(),
            }
        )
