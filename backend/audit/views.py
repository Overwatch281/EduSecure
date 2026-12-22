from rest_framework import viewsets

from accounts.permissions import IsStaffRole

from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(viewsets.ReadOnlyModelViewSet):
    """Consultation du journal d'audit, réservée à l'administration et à la direction."""

    serializer_class = AuditLogSerializer
    permission_classes = [IsStaffRole]

    def get_queryset(self):
        qs = AuditLog.objects.all()
        params = self.request.query_params
        if action := params.get("action"):
            qs = qs.filter(action=action)
        if username := params.get("username"):
            qs = qs.filter(username=username)
        if target_type := params.get("target_type"):
            qs = qs.filter(target_type=target_type)
        return qs
