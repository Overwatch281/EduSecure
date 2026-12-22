from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.models import Role
from accounts.permissions import has_role


class TeacherOrStaffWrite(BasePermission):
    """Lecture pour tous (filtrée par la vue) ; écriture pour la direction et les enseignants.

    La vérification fine (l'enseignant enseigne-t-il dans cette classe ?) est faite par le serializer
    et par le filtrage des requêtes.
    """

    message = "Action réservée aux enseignants et à la direction."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        if request.method == "DELETE":
            return has_role(request.user, Role.ADMIN, Role.DIRECTION) or getattr(view, "teacher_can_delete", False)
        return has_role(request.user, Role.ADMIN, Role.DIRECTION, Role.TEACHER)
