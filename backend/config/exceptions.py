from rest_framework.exceptions import PermissionDenied
from rest_framework.views import exception_handler

from audit.models import AuditAction
from audit.services import log_action


def audited_exception_handler(exc, context):
    """Gestion d'erreurs DRF standard, plus la journalisation des refus d'accès (403)."""
    request = context.get("request")
    if isinstance(exc, PermissionDenied) and request is not None and request.user.is_authenticated:
        log_action(
            request,
            AuditAction.ACCESS_DENIED,
            details={"méthode": request.method, "chemin": request.path[:200]},
        )
    return exception_handler(exc, context)
