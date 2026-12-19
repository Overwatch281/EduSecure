from django.conf import settings
from django.db import models

from school.models import SchoolClass


class Notification(models.Model):
    """Notification interne destinée à un utilisateur."""

    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications")
    title = models.CharField("titre", max_length=150)
    body = models.CharField("message", max_length=500, blank=True)
    link = models.CharField("lien", max_length=200, blank=True, help_text="Chemin relatif dans l'application")
    is_read = models.BooleanField("lue", default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "notification"
        ordering = ["-created_at", "-id"]
        indexes = [models.Index(fields=["recipient", "is_read"])]

    def __str__(self) -> str:
        return f"{self.recipient} : {self.title}"


class Announcement(models.Model):
    class Audience(models.TextChoices):
        ALL = "ALL", "Tout le monde"
        STAFF = "STAFF", "Administration et direction"
        TEACHERS = "TEACHERS", "Enseignants"
        FAMILIES = "FAMILIES", "Élèves et parents"
        CLASS = "CLASS", "Une classe (élèves, parents et enseignants)"

    title = models.CharField("titre", max_length=150)
    body = models.TextField("message", max_length=5000)
    audience = models.CharField("destinataires", max_length=20, choices=Audience.choices, default=Audience.ALL)
    school_class = models.ForeignKey(
        SchoolClass,
        null=True,
        blank=True,
        on_delete=models.CASCADE,
        related_name="announcements",
        verbose_name="classe",
    )
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        verbose_name = "annonce"
        ordering = ["-created_at", "-id"]

    def __str__(self) -> str:
        return self.title
