import uuid
from pathlib import Path

from django.conf import settings
from django.db import models

from school.models import Student


def storage_path(instance, filename):
    """Nom de fichier aléatoire : le nom d'origine n'est jamais utilisé sur le disque."""
    extension = Path(filename).suffix.lower()
    return f"documents/{uuid.uuid4().hex}{extension}"


class Document(models.Model):
    class Category(models.TextChoices):
        CERTIFICATE = "CERTIFICATE", "Certificat"
        JUSTIFICATION = "JUSTIFICATION", "Justificatif d'absence"
        REPORT = "REPORT", "Bulletin"
        ADMINISTRATIVE = "ADMINISTRATIVE", "Pièce administrative"
        OTHER = "OTHER", "Autre"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="documents", verbose_name="élève")
    title = models.CharField("titre", max_length=150)
    category = models.CharField("catégorie", max_length=20, choices=Category.choices, default=Category.OTHER)
    file = models.FileField("fichier", upload_to=storage_path)
    original_name = models.CharField("nom d'origine", max_length=255)
    content_type = models.CharField(max_length=100)
    size = models.PositiveIntegerField("taille (octets)")
    sha256 = models.CharField(max_length=64)
    visible_to_family = models.BooleanField("visible par la famille", default=True)
    uploaded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+", verbose_name="déposé par"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "document"
        ordering = ["-created_at"]

    def delete(self, *args, **kwargs):
        stored = self.file.name
        super().delete(*args, **kwargs)
        if stored:
            self.file.storage.delete(stored)

    def __str__(self) -> str:
        return f"{self.title} ({self.student})"
