from decimal import Decimal

from django.db.models import Q

from accounts.models import Role, User

from .models import Announcement, Notification


def fmt_score(value) -> str:
    """12.50 -> 12,5 ; 20.00 -> 20."""
    text = f"{Decimal(value).normalize():f}"
    return text.replace(".", ",")


def grade_result(grade) -> str:
    if grade.is_absent:
        return "absent"
    if grade.score is None:
        return "non noté"
    return f"{fmt_score(grade.score)}/{fmt_score(grade.evaluation.max_score)}"


def notify(users, title: str, body: str = "", link: str = "") -> int:
    """Crée une notification pour chaque utilisateur actif (doublons et comptes inactifs ignorés)."""
    recipients = {u.pk: u for u in users if u is not None and u.is_active}
    Notification.objects.bulk_create(
        [Notification(recipient=u, title=title[:150], body=body[:500], link=link[:200]) for u in recipients.values()]
    )
    return len(recipients)


def family_of(student):
    """Le compte de l'élève et ceux de ses parents."""
    users = list(student.parents.all())
    if student.user_id:
        users.append(student.user)
    return users


def announcement_recipients(announcement: Announcement):
    audience = Announcement.Audience
    users = User.objects.filter(is_active=True)
    if announcement.audience == audience.STAFF:
        return users.filter(role__in=[Role.ADMIN, Role.DIRECTION])
    if announcement.audience == audience.TEACHERS:
        return users.filter(role=Role.TEACHER)
    if announcement.audience == audience.FAMILIES:
        return users.filter(role__in=[Role.STUDENT, Role.PARENT])
    if announcement.audience == audience.CLASS and announcement.school_class_id:
        cls = announcement.school_class
        return users.filter(
            Q(student_profile__school_class=cls)
            | Q(children__school_class=cls)
            | Q(teacher_profile__classes=cls)
            | Q(teacher_profile__main_classes=cls)
        ).distinct()
    return users


def visible_announcements(user):
    """Annonces qu'un utilisateur peut lire."""
    qs = Announcement.objects.select_related("school_class", "author")
    if user.is_superuser or user.role in (Role.ADMIN, Role.DIRECTION):
        return qs
    audience = Announcement.Audience
    allowed = Q(audience=audience.ALL) | Q(author=user)
    if user.role == Role.TEACHER:
        allowed |= Q(audience=audience.TEACHERS) | Q(
            Q(audience=audience.CLASS)
            & (Q(school_class__teachers__user=user) | Q(school_class__main_teacher__user=user))
        )
    else:
        allowed |= Q(audience=audience.FAMILIES) | Q(
            Q(audience=audience.CLASS)
            & (Q(school_class__students__user=user) | Q(school_class__students__parents=user))
        )
    return qs.filter(allowed).distinct()
