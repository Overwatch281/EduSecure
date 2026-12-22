from rest_framework.permissions import SAFE_METHODS, BasePermission

from .models import Role


def has_role(user, *roles) -> bool:
    return bool(user and user.is_authenticated and (user.is_superuser or user.role in roles))


class IsAdmin(BasePermission):
    message = "Réservé aux administrateurs."

    def has_permission(self, request, view):
        return has_role(request.user, Role.ADMIN)


class IsStaffRole(BasePermission):
    """Administrateurs et direction."""

    message = "Réservé à l'administration et à la direction."

    def has_permission(self, request, view):
        return has_role(request.user, Role.ADMIN, Role.DIRECTION)


class StaffWriteOthersRead(BasePermission):
    """Lecture pour tout utilisateur connecté (filtrée par la vue), écriture pour la direction."""

    message = "Modification réservée à l'administration et à la direction."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return has_role(request.user, Role.ADMIN, Role.DIRECTION)
