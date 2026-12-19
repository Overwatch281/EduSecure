from django.db.models import Q
from rest_framework import viewsets

from accounts.models import Role
from accounts.permissions import StaffWriteOthersRead, has_role
from audit.services import AuditedModelViewSetMixin
from school.views import visible_classes

from .models import TimeSlot
from .serializers import TimeSlotSerializer


class TimeSlotViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """Emploi du temps. Lecture selon le rôle, saisie par la direction."""

    serializer_class = TimeSlotSerializer
    permission_classes = [StaffWriteOthersRead]

    def get_queryset(self):
        user = self.request.user
        qs = TimeSlot.objects.select_related("school_class", "subject", "teacher__user")
        if not has_role(user, Role.ADMIN, Role.DIRECTION):
            visible = Q(school_class__in=visible_classes(user))
            if user.role == Role.TEACHER:
                visible |= Q(teacher__user=user)
            qs = qs.filter(visible).distinct()
        params = self.request.query_params
        if (school_class := params.get("school_class")) and school_class.isdigit():
            qs = qs.filter(school_class_id=school_class)
        if (teacher := params.get("teacher")) and teacher.isdigit():
            qs = qs.filter(teacher_id=teacher)
        if params.get("mine") == "true" and user.role == Role.TEACHER:
            qs = qs.filter(teacher__user=user)
        return qs
