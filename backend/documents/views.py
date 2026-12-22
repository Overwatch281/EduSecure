from django.db.models import Q
from django.http import FileResponse, Http404
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import SAFE_METHODS, BasePermission

from accounts.models import Role
from accounts.permissions import has_role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action
from school.views import visible_students

from .models import Document
from .serializers import DocumentSerializer, can_upload_for
from .validation import RejectedUploadLogMixin


class DocumentPermission(BasePermission):
    message = "Action non autorisée sur les documents."

    def has_permission(self, request, view):
        user = request.user
        if not (user and user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        if request.method == "POST":
            return has_role(user, Role.ADMIN, Role.DIRECTION, Role.TEACHER, Role.PARENT)
        # Modification et suppression : direction seulement.
        return has_role(user, Role.ADMIN, Role.DIRECTION)


class DocumentViewSet(RejectedUploadLogMixin, AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """Documents d'élèves. Les fichiers ne sont jamais servis publiquement : seulement via /download/."""

    serializer_class = DocumentSerializer
    permission_classes = [DocumentPermission]

    def get_queryset(self):
        user = self.request.user
        qs = Document.objects.select_related("student", "uploaded_by")
        if not has_role(user, Role.ADMIN, Role.DIRECTION):
            qs = qs.filter(student__in=visible_students(user))
            if user.role in (Role.PARENT, Role.STUDENT):
                qs = qs.filter(Q(visible_to_family=True) | Q(uploaded_by=user))
        if (student := self.request.query_params.get("student")) and student.isdigit():
            qs = qs.filter(student_id=student)
        return qs

    def perform_create(self, serializer):
        student = serializer.validated_data["student"]
        if not can_upload_for(self.request.user, student):
            raise PermissionDenied("Vous ne pouvez pas déposer de document pour cet élève.")
        instance = serializer.save(uploaded_by=self.request.user)
        log_action(
            self.request,
            AuditAction.CREATE,
            target=instance,
            details={"fichier": instance.original_name, "taille": instance.size, "sha256": instance.sha256},
        )

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        try:
            document = self.get_object()
        except Http404:
            # Le document existe mais n'est pas accessible à cet utilisateur : tentative à tracer.
            existing = Document.objects.filter(pk=pk).first() if str(pk).isdigit() else None
            if existing is not None:
                log_action(request, AuditAction.ACCESS_DENIED, target=existing, details={"action": "téléchargement"})
            raise
        log_action(request, AuditAction.DOWNLOAD, target=document)
        response = FileResponse(
            document.file.open("rb"),
            as_attachment=True,
            filename=document.original_name,
            content_type=document.content_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'"
        response["Cache-Control"] = "private, no-store"
        return response
