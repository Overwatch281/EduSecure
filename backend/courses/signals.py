from django.db.models.signals import post_delete
from django.dispatch import receiver

from .models import Resource, Submission


@receiver(post_delete, sender=Submission)
@receiver(post_delete, sender=Resource)
def delete_stored_file(sender, instance, **kwargs):
    """Supprime le fichier du disque, y compris quand la ressource part avec sa section ou son cours."""
    if instance.file:
        instance.file.storage.delete(instance.file.name)
