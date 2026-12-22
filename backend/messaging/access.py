"""Qui peut écrire à qui."""

from django.db.models import Q

from accounts.models import Role, User
from accounts.permissions import has_role
from school.views import visible_classes


def contacts(user):
    """Les comptes à qui `user` peut envoyer un nouveau message.

    - Direction et administration : tout le monde.
    - Enseignants : l'équipe, les autres enseignants, les élèves de leurs classes et leurs parents.
    - Élèves et parents : la direction et les enseignants de leurs classes (pas d'échanges entre élèves).
    Répondre dans une conversation existante reste toujours possible pour ses participants.
    """
    users = User.objects.filter(is_active=True).exclude(pk=user.pk)
    if has_role(user, Role.ADMIN, Role.DIRECTION):
        return users
    classes = visible_classes(user)
    class_teachers = Q(teacher_profile__classes__in=classes) | Q(teacher_profile__main_classes__in=classes)
    if user.role == Role.TEACHER:
        return users.filter(
            Q(role__in=[Role.ADMIN, Role.DIRECTION, Role.TEACHER])
            | Q(student_profile__school_class__in=classes, student_profile__is_active=True)
            | Q(children__school_class__in=classes, children__is_active=True)
        ).distinct()
    if user.role in (Role.STUDENT, Role.PARENT):
        return users.filter(Q(role=Role.DIRECTION) | (Q(role=Role.TEACHER) & class_teachers)).distinct()
    return users.none()


def display_name(user) -> str:
    if user is None:
        return "Compte supprimé"
    return f"{user.first_name} {user.last_name}".strip() or user.username


def contact_label(user) -> str:
    """« Awa Diallo · Enseignant », « Moussa Traore · Parent de Alice Kone »."""
    detail = user.get_role_display()
    if user.role == Role.PARENT:
        children = ", ".join(f"{c.first_name} {c.last_name}" for c in user.children.all()[:3])
        if children:
            elided = children[:1].lower() in "aeiouyhâéèêîôû"
            detail = f"Parent d'{children}" if elided else f"Parent de {children}"
    elif user.role == Role.STUDENT and getattr(user, "student_profile", None) and user.student_profile.school_class:
        detail = f"Élève · {user.student_profile.school_class.name}"
    return f"{display_name(user)} · {detail}"
