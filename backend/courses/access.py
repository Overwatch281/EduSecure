"""Qui voit et qui modifie quel cours."""

from django.db.models import Q

from accounts.models import Role
from accounts.permissions import has_role
from school.views import visible_classes

from .models import Course


def is_staff(user) -> bool:
    return has_role(user, Role.ADMIN, Role.DIRECTION)


def visible_courses(user):
    """Direction : tout. Enseignant : ses cours et ceux de ses classes. Familles : cours publiés de leurs classes."""
    qs = Course.objects.select_related("school_class", "subject", "teacher__user")
    if is_staff(user):
        return qs
    if user.role == Role.TEACHER:
        return qs.filter(Q(teacher__user=user) | Q(school_class__in=visible_classes(user))).distinct()
    if user.role in (Role.STUDENT, Role.PARENT):
        return qs.filter(is_published=True, school_class__in=visible_classes(user))
    return qs.none()


def can_edit(user, course) -> bool:
    """La direction et l'enseignant responsable du cours."""
    if is_staff(user):
        return True
    return user.role == Role.TEACHER and course.teacher_id is not None and course.teacher.user_id == user.id


def sees_hidden(user, course) -> bool:
    """Les sections et ressources masquées restent visibles pour l'équipe pédagogique."""
    return is_staff(user) or user.role == Role.TEACHER


def student_of(user):
    """Le dossier élève lié au compte, s'il existe."""
    if user.role != Role.STUDENT:
        return None
    return getattr(user, "student_profile", None)
