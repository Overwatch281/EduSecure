from django.conf import settings
from django.db import models


class AuditAction(models.TextChoices):
    LOGIN = "LOGIN", "Connexion"
    LOGIN_FAILED = "LOGIN_FAILED", "Échec de connexion"
    LOGOUT = "LOGOUT", "Déconnexion"
    PASSWORD_CHANGE = "PASSWORD_CHANGE", "Changement de mot de passe"
    CREATE = "CREATE", "Création"
    UPDATE = "UPDATE", "Modification"
    DELETE = "DELETE", "Suppression"
    DEACTIVATE = "DEACTIVATE", "Désactivation"
    REACTIVATE = "REACTIVATE", "Réactivation"
    DOWNLOAD = "DOWNLOAD", "Téléchargement"
    ACCESS_DENIED = "ACCESS_DENIED", "Accès refusé"
    ACCOUNT_LOCKED = "ACCOUNT_LOCKED", "Compte verrouillé"
    ACCOUNT_UNLOCKED = "ACCOUNT_UNLOCKED", "Compte déverrouillé"
    PASSWORD_RESET = "PASSWORD_RESET", "Réinitialisation du mot de passe"
    TWO_FACTOR_ENABLED = "TWO_FACTOR_ENABLED", "Double authentification activée"
    TWO_FACTOR_DISABLED = "TWO_FACTOR_DISABLED", "Double authentification désactivée"
    SESSIONS_REVOKED = "SESSIONS_REVOKED", "Déconnexion de tous les appareils"
    BACKUP_CREATED = "BACKUP_CREATED", "Sauvegarde créée"
    BACKUP_RESTORED = "BACKUP_RESTORED", "Sauvegarde restaurée"
    UPLOAD_REJECTED = "UPLOAD_REJECTED", "Fichier refusé"


class ImmutableAuditError(Exception):
    pass


class AuditLog(models.Model):
    """Trace non modifiable des actions sensibles."""

    timestamp = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    # Copie du nom et du rôle au moment de l'action, pour garder la trace même si le compte change.
    username = models.CharField(max_length=150, blank=True)
    role = models.CharField(max_length=20, blank=True)
    action = models.CharField(max_length=30, choices=AuditAction.choices, db_index=True)
    target_type = models.CharField(max_length=100, blank=True)
    target_id = models.CharField(max_length=64, blank=True)
    target_repr = models.CharField(max_length=255, blank=True)
    details = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=255, blank=True)

    class Meta:
        verbose_name = "entrée du journal d'audit"
        verbose_name_plural = "journal d'audit"
        ordering = ["-timestamp", "-id"]

    def save(self, *args, **kwargs):
        if self.pk is not None:
            raise ImmutableAuditError("Le journal d'audit ne peut pas être modifié.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ImmutableAuditError("Le journal d'audit ne peut pas être supprimé.")

    def __str__(self) -> str:
        return f"{self.timestamp:%Y-%m-%d %H:%M} {self.username} {self.action} {self.target_repr}"
