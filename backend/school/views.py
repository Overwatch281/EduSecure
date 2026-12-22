from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import PermissionDenied

from accounts.models import Role
from accounts.permissions import StaffWriteOthersRead, has_role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action

from .models import Department, Enrollment, Program, SchoolClass, SchoolYear, Student, Teacher
from .serializers import (
    DepartmentSerializer,
    EnrollmentSerializer,
    ProgramSerializer,
    SchoolClassSerializer,
    SchoolYearSerializer,
    StudentSerializer,
    TeacherSerializer,
)


def visible_classes(user):
    """Classes qu'un utilisateur a le droit de voir selon son rôle."""
    qs = SchoolClass.objects.all()
    if has_role(user, Role.ADMIN, Role.DIRECTION):
        return qs
    if user.role == Role.TEACHER:
        return qs.filter(Q(teachers__user=user) | Q(main_teacher__user=user)).distinct()
    if user.role == Role.STUDENT:
        return qs.filter(students__user=user)
    if user.role == Role.PARENT:
        return qs.filter(students__parents=user).distinct()
    return qs.none()


def visible_students(user):
    qs = Student.objects.select_related("school_class")
    if has_role(user, Role.ADMIN, Role.DIRECTION):
        return qs
    if user.role == Role.TEACHER:
        return qs.filter(school_class__in=visible_classes(user), is_active=True)
    if user.role == Role.STUDENT:
        return qs.filter(user=user)
    if user.role == Role.PARENT:
        return qs.filter(parents=user)
    return qs.none()


class SchoolYearViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = SchoolYear.objects.all()
    serializer_class = SchoolYearSerializer
    permission_classes = [StaffWriteOthersRead]


class DepartmentViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    permission_classes = [StaffWriteOthersRead]


class ProgramViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    queryset = Program.objects.select_related("department")
    serializer_class = ProgramSerializer
    permission_classes = [StaffWriteOthersRead]


class TeacherViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = TeacherSerializer
    permission_classes = [StaffWriteOthersRead]

    def get_queryset(self):
        user = self.request.user
        qs = Teacher.objects.select_related("user")
        if has_role(user, Role.ADMIN, Role.DIRECTION):
            return qs
        classes = visible_classes(user)
        return qs.filter(Q(classes__in=classes) | Q(main_classes__in=classes) | Q(user=user)).distinct()


class SchoolClassViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = SchoolClassSerializer
    permission_classes = [StaffWriteOthersRead]

    def get_queryset(self):
        qs = visible_classes(self.request.user).select_related("school_year").prefetch_related("teachers")
        if year := self.request.query_params.get("school_year"):
            qs = qs.filter(school_year_id=year) if year.isdigit() else qs.none()
        if program := self.request.query_params.get("program"):
            qs = qs.filter(program_id=program) if program.isdigit() else qs.none()
        return qs


class StudentViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = StudentSerializer
    permission_classes = [StaffWriteOthersRead]

    def get_queryset(self):
        qs = visible_students(self.request.user).prefetch_related("parents")
        params = self.request.query_params
        if school_class := params.get("school_class"):
            qs = qs.filter(school_class_id=school_class) if school_class.isdigit() else qs.none()
        if search := params.get("search"):
            qs = qs.filter(
                Q(last_name__icontains=search)
                | Q(first_name__icontains=search)
                | Q(registration_number__icontains=search)
            )
        return qs

    def perform_destroy(self, instance):
        # Un élève n'est jamais supprimé : il est marqué inactif, son historique reste.
        instance.is_active = False
        instance.save(update_fields=["is_active", "updated_at"])
        log_action(self.request, AuditAction.DEACTIVATE, target=instance)


class EnrollmentViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """Inscriptions. Valider une inscription place l'élève dans la classe."""

    serializer_class = EnrollmentSerializer
    permission_classes = [StaffWriteOthersRead]

    def get_queryset(self):
        qs = Enrollment.objects.select_related("student", "school_class").filter(
            student__in=visible_students(self.request.user)
        )
        if (year := self.request.query_params.get("school_year")) and year.isdigit():
            qs = qs.filter(school_year_id=year)
        if (status := self.request.query_params.get("status")) in Enrollment.Status.values:
            qs = qs.filter(status=status)
        return qs

    def _apply(self, enrollment):
        student = enrollment.student
        if enrollment.status == Enrollment.Status.VALIDATED and enrollment.school_year.is_current:
            student.school_class = enrollment.school_class
            student.save(update_fields=["school_class", "updated_at"])
        elif enrollment.status == Enrollment.Status.CANCELLED and student.school_class_id == enrollment.school_class_id:
            student.school_class = None
            student.save(update_fields=["school_class", "updated_at"])

    def perform_create(self, serializer):
        super().perform_create(serializer)
        self._apply(serializer.instance)

    def perform_update(self, serializer):
        super().perform_update(serializer)
        self._apply(serializer.instance)

    def perform_destroy(self, instance):
        raise PermissionDenied("Une inscription ne se supprime pas : passez-la au statut « Annulée ».")
