from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Role(models.TextChoices):
    ADMIN = "ADMIN", "Administrateur"
    DIRECTION = "DIRECTION", "Direction"
    TEACHER = "TEACHER", "Enseignant"
    STUDENT = "STUDENT", "Élève"
    PARENT = "PARENT", "Parent"


def avatar_path(instance, filename):
    # Nom aléatoire : le chemin ne révèle ni l'identifiant ni le nom de la personne.
    import secrets

    return f"avatars/{secrets.token_hex(16)}.jpg"


class User(AbstractUser):
    """Utilisateur de la plateforme, avec un rôle unique qui détermine ses droits."""

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.STUDENT)
    phone = models.CharField("téléphone", max_length=30, blank=True)
    avatar = models.FileField("photo de profil", upload_to=avatar_path, blank=True)

    # Verrouillage temporaire après plusieurs échecs de connexion.
    failed_login_count = models.PositiveSmallIntegerField("échecs de connexion consécutifs", default=0)
    locked_until = models.DateTimeField("verrouillé jusqu'à", null=True, blank=True)
    # Double authentification (TOTP). Le secret est chiffré en base.
    totp_secret = models.TextField("secret 2FA chiffré", blank=True)
    totp_enabled = models.BooleanField("double authentification active", default=False)
    totp_last_step = models.BigIntegerField(default=0)
    # Les jetons émis avant cette date sont refusés (« déconnecter tous les appareils »).
    sessions_revoked_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "utilisateur"
        ordering = ["last_name", "first_name"]

    @property
    def is_staff_role(self) -> bool:
        """Administrateurs et direction gèrent l'établissement."""
        return self.is_superuser or self.role in {Role.ADMIN, Role.DIRECTION}

    @property
    def is_locked(self) -> bool:
        return self.locked_until is not None and self.locked_until > timezone.now()

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = Role.ADMIN
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.get_full_name() or self.username
