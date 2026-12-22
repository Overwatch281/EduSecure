from django.http import FileResponse
from rest_framework import status
from rest_framework.permissions import BasePermission
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import Role
from audit.models import AuditAction
from audit.services import log_action

from .services import BackupError, backup_path, create_backup, list_backups


class IsAdministrator(BasePermission):
    """Une sauvegarde contient toutes les données : réservé aux administrateurs."""

    message = "Réservé aux administrateurs."

    def has_permission(self, request, view):
        user = request.user
        return bool(user and user.is_authenticated and (user.is_superuser or user.role == Role.ADMIN))


def _serialize(info):
    return {"name": info.name, "size": info.size, "created_at": info.created_at}


class BackupListView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request):
        return Response([_serialize(b) for b in list_backups()])

    def post(self, request):
        try:
            info = create_backup()
        except BackupError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
        log_action(request, AuditAction.BACKUP_CREATED, details={"fichier": info.name, "origine": "interface"})
        return Response(_serialize(info), status=status.HTTP_201_CREATED)


class BackupDownloadView(APIView):
    permission_classes = [IsAdministrator]

    def get(self, request, name):
        try:
            path = backup_path(name)
        except BackupError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_404_NOT_FOUND)
        log_action(request, AuditAction.DOWNLOAD, details={"sauvegarde": name})
        response = FileResponse(open(path, "rb"), as_attachment=True, filename=name)
        response["Content-Type"] = "application/octet-stream"
        response["X-Content-Type-Options"] = "nosniff"
        return response
