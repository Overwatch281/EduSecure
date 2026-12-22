"""Attribution des badges et certificats."""

from decimal import Decimal

from notifications.services import family_of, notify

from .models import Badge, BadgeAward


def meets(badge: Badge, student, book=None) -> bool:
    from .gradebook import build_gradebook
    from .serializers import course_progress

    if badge.criterion == Badge.Criterion.COMPLETION:
        progress = course_progress(badge.course, student)
        return progress["total"] > 0 and progress["done"] >= progress["total"]
    if badge.criterion == Badge.Criterion.AVERAGE and badge.threshold is not None:
        book = book or build_gradebook(badge.course)
        row = next((r for r in book["rows"] if r["student"] == student.id), None)
        return bool(row and row["average"] is not None and Decimal(row["average"]) >= badge.threshold)
    return False


def award(badge: Badge, student, by=None) -> BadgeAward | None:
    """Crée l'attribution (si elle n'existe pas encore) et prévient l'élève et ses parents."""
    obj, created = BadgeAward.objects.get_or_create(badge=badge, student=student, defaults={"awarded_by": by})
    if not created:
        return None
    kind = "Certificat" if badge.is_certificate else "Badge"
    notify(
        family_of(student),
        f"{kind} obtenu : {badge.name}",
        f"{badge.course.title} · {student.first_name} {student.last_name}",
        "/mes-badges",
    )
    return obj


def evaluate(course, student) -> int:
    """Attribue les badges automatiques que l'élève vient de mériter. Les badges acquis ne sont jamais retirés."""
    if student is None or not student.is_active or not course.is_published:
        return 0
    pending = course.badges.exclude(criterion=Badge.Criterion.MANUAL).exclude(awards__student=student)
    count, book = 0, None
    for badge in pending:
        if badge.criterion == Badge.Criterion.AVERAGE and book is None:
            from .gradebook import build_gradebook

            book = build_gradebook(course)
        if meets(badge, student, book) and award(badge, student):
            count += 1
    return count


def evaluate_all(badge: Badge) -> int:
    """À la création d'un badge automatique : élèves qui le méritent déjà."""
    if badge.criterion == Badge.Criterion.MANUAL or not badge.course.is_published:
        return 0
    from .gradebook import build_gradebook

    book = build_gradebook(badge.course) if badge.criterion == Badge.Criterion.AVERAGE else None
    count = 0
    for student in badge.course.school_class.students.filter(is_active=True):
        if meets(badge, student, book) and award(badge, student):
            count += 1
    return count
