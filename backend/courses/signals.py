from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import Attempt, Completion, Resource, Submission


@receiver(post_delete, sender=Submission)
@receiver(post_delete, sender=Resource)
def delete_stored_file(sender, instance, **kwargs):
    """Supprime le fichier du disque, y compris quand la ressource part avec sa section ou son cours."""
    if instance.file:
        instance.file.storage.delete(instance.file.name)


@receiver(post_save, sender=Completion)
@receiver(post_save, sender=Submission)
@receiver(post_save, sender=Attempt)
def check_badges(sender, instance, **kwargs):
    """Une activité terminée ou notée peut débloquer un badge."""
    from .badges import evaluate

    if sender is Attempt and instance.submitted_at is None:
        return
    if sender is Completion:
        course = instance.resource.section.course
    elif sender is Submission:
        course = instance.assignment.section.course
    else:
        course = instance.quiz.section.course
    evaluate(course, instance.student)
