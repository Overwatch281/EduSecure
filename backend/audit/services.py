from django.conf import settings
from django.forms.models import model_to_dict

from .models import AuditAction, AuditLog

# Champs jamais recopiés dans le journal.
SENSITIVE_FIELDS = {"password"}
_UNSET = object()


def _client_ip(request) -> str | None:
    # Derrière notre Nginx, l'adresse réelle est dans X-Real-IP. Sans proxy de confiance,
    # cet en-tête est falsifiable : il n'est lu que si AUDIT_TRUST_X_REAL_IP est activé.
    if settings.AUDIT_TRUST_X_REAL_IP and request.META.get("HTTP_X_REAL_IP"):
        return request.META["HTTP_X_REAL_IP"]
    return request.META.get("REMOTE_ADDR")


def log_action(request, action, target=None, details=None, user=_UNSET) -> AuditLog:
    """Enregistre une action dans le journal d'audit.

    `user` vaut par défaut l'utilisateur de la requête ; passer `None` pour une action anonyme.
    """
    if user is _UNSET:
        user = getattr(request, "user", None)
    if user is not None and not user.is_authenticated:
        user = None
    entry = AuditLog(
        user=user,
        username=user.get_username() if user else "",
        role=getattr(user, "role", "") if user else "",
        action=action,
        details=details or {},
        ip_address=_client_ip(request) if request else None,
        user_agent=(request.META.get("HTTP_USER_AGENT", "") if request else "")[:255],
    )
    if target is not None:
        entry.target_type = target._meta.label
        entry.target_id = str(target.pk)
        entry.target_repr = str(target)[:255]
    entry.save()
    return entry


def _snapshot(instance) -> dict:
    data = model_to_dict(instance)
    return {k: str(v) if v is not None else None for k, v in data.items() if k not in SENSITIVE_FIELDS}


class AuditedModelViewSetMixin:
    """Journalise automatiquement les créations, modifications et suppressions d'un ViewSet."""

    def perform_create(self, serializer):
        instance = serializer.save()
        log_action(self.request, AuditAction.CREATE, target=instance)

    def perform_update(self, serializer):
        before = _snapshot(serializer.instance)
        instance = serializer.save()
        after = _snapshot(instance)
        changes = {k: {"avant": before.get(k), "après": v} for k, v in after.items() if before.get(k) != v}
        if "password" in serializer.validated_data:
            changes["password"] = "modifié"
        log_action(self.request, AuditAction.UPDATE, target=instance, details={"changements": changes})

    def perform_destroy(self, instance):
        log_action(self.request, AuditAction.DELETE, target=instance)
        instance.delete()
