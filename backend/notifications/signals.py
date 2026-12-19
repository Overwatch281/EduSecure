"""Notifications automatiques sur les événements scolaires."""

from django.db.models.signals import post_save
from django.dispatch import receiver

from academics.models import Absence, Grade
from documents.models import Document
from school.models import Enrollment

from .services import family_of, grade_result, notify


@receiver(post_save, sender=Grade)
def grade_saved(sender, instance, created, **kwargs):
    if kwargs.get("raw"):  # chargement de données (restauration) : pas de notification
        return
    ev = instance.evaluation
    result = grade_result(instance)
    verb = "Nouvelle note" if created else "Note modifiée"
    notify(
        family_of(instance.student),
        f"{verb} en {ev.subject.name}",
        f"{instance.student} : {result} — {ev.title}",
        "/notes",
    )


@receiver(post_save, sender=Absence)
def absence_saved(sender, instance, created, **kwargs):
    if kwargs.get("raw"):  # chargement de données (restauration) : pas de notification
        return
    if created:
        what = "Retard" if instance.kind == Absence.Kind.LATE else "Absence"
        when = instance.date.strftime("%d/%m/%Y")
        detail = f" ({instance.period})" if instance.period else ""
        notify(family_of(instance.student), f"{what} signalé(e) le {when}", f"{instance.student}{detail}", "/absences")
    elif instance.is_justified:
        notify(
            family_of(instance.student),
            "Absence justifiée",
            f"{instance.student}, le {instance.date:%d/%m/%Y} : {instance.reason}",
            "/absences",
        )


@receiver(post_save, sender=Document)
def document_saved(sender, instance, created, **kwargs):
    if kwargs.get("raw"):  # chargement de données (restauration) : pas de notification
        return
    if created and instance.visible_to_family:
        family = [u for u in family_of(instance.student) if u != instance.uploaded_by]
        notify(family, "Nouveau document disponible", f"{instance.title} ({instance.student})", "/documents")


@receiver(post_save, sender=Enrollment)
def enrollment_saved(sender, instance, created, **kwargs):
    if kwargs.get("raw"):  # chargement de données (restauration) : pas de notification
        return
    notify(
        family_of(instance.student),
        f"Inscription : {instance.get_status_display().lower()}",
        f"{instance.student} — {instance.school_class.name}, {instance.school_year}",
        "/",
    )
