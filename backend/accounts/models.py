from django.contrib.auth.models import AbstractUser
from django.db import models


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Administrateur"
    DIRECTION = "DIRECTION", "Direction"
    TEACHER = "TEACHER", "Enseignant"
    STUDENT = "STUDENT", "Élève"
    PARENT = "PARENT", "Parent"


class User(AbstractUser):
    """Utilisateur de la plateforme, avec un rôle unique qui détermine ses droits."""

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    phone = models.CharField("téléphone", max_length=30, blank=True)

    class Meta:
        verbose_name = "utilisateur"
        ordering = ["last_name", "first_name"]

    @property
    def is_staff_role(self) -> bool:
        """Administrateurs et direction gèrent l'établissement."""
        return self.is_superuser or self.role in {Role.ADMIN, Role.DIRECTION}

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = Role.ADMIN
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.get_full_name() or self.username
