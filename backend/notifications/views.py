from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import SAFE_METHODS, BasePermission
from rest_framework.response import Response

from accounts.models import Role
from accounts.permissions import has_role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action

from .models import Notification
from .serializers import AnnouncementSerializer, NotificationSerializer
from .services import announcement_recipients, notify, visible_announcements


class NotificationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Notifications de l'utilisateur connecté uniquement."""

    serializer_class = NotificationSerializer

    def get_queryset(self):
        qs = Notification.objects.filter(recipient=self.request.user)
        if self.request.query_params.get("unread") == "true":
            qs = qs.filter(is_read=False)
        return qs

    @action(detail=False, methods=["get"])
    def unread_count(self, request):
        return Response({"count": Notification.objects.filter(recipient=request.user, is_read=False).count()})

    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        updated = Notification.objects.filter(recipient=request.user, pk=pk).update(is_read=True)
        return Response({"updated": updated}, status=200 if updated else 404)

    @action(detail=False, methods=["post"])
    def read_all(self, request):
        updated = Notification.objects.filter(recipient=request.user, is_read=False).update(is_read=True)
        return Response({"updated": updated})


class AnnouncementPermission(BasePermission):
    message = "Seuls la direction et les enseignants publient des annonces."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        if request.method == "POST":
            return has_role(request.user, Role.ADMIN, Role.DIRECTION, Role.TEACHER)
        return has_role(request.user, Role.ADMIN, Role.DIRECTION)


class AnnouncementViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = AnnouncementSerializer
    permission_classes = [AnnouncementPermission]
    http_method_names = ["get", "post", "delete", "head", "options"]

    def get_queryset(self):
        return visible_announcements(self.request.user)

    def perform_create(self, serializer):
        announcement = serializer.save(author=self.request.user)
        recipients = [u for u in announcement_recipients(announcement) if u != self.request.user]
        count = notify(recipients, f"Annonce : {announcement.title}", announcement.body[:200], "/annonces")
        log_action(self.request, AuditAction.CREATE, target=announcement, details={"destinataires": count})
