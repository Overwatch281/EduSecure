"""Classes virtuelles : planification, notification, lien de connexion et présences."""

import secrets
from datetime import timedelta

from django.utils import timezone
from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from accounts.models import Role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action
from notifications.models import Notification
from notifications.services import family_of, notify

from .access import can_edit, is_staff, visible_courses
from .models import Course, SessionJoin, VirtualSession

# On peut rejoindre 15 minutes avant le début, et jusqu'à la fin prévue.
EARLY = timedelta(minutes=15)


def is_joinable(session, now=None) -> bool:
    now = now or timezone.now()
    return session.starts_at - EARLY <= now <= session.starts_at + timedelta(minutes=session.duration_minutes)


def _https(value: str, field: str) -> str:
    if value and not value.lower().startswith("https://"):
        raise ValidationError({field: "Le lien doit commencer par https:// (connexion chiffrée)."})
    return value


class VirtualSessionSerializer(serializers.ModelSerializer):
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all())
    generate_jitsi = serializers.BooleanField(write_only=True, required=False, default=False)
    url = serializers.URLField(max_length=500, required=False, allow_blank=True)
    ends_at = serializers.SerializerMethodField()
    starts_at_input = serializers.SerializerMethodField()
    status = serializers.SerializerMethodField()
    joinable = serializers.SerializerMethodField()
    join_count = serializers.SerializerMethodField()
    course_title = serializers.CharField(source="course.title", read_only=True)

    class Meta:
        model = VirtualSession
        fields = [
            "id",
            "course",
            "course_title",
            "title",
            "description",
            "starts_at",
            "duration_minutes",
            "ends_at",
            "starts_at_input",
            "url",
            "generate_jitsi",
            "recording_url",
            "is_visible",
            "status",
            "joinable",
            "join_count",
        ]

    def validate_duration_minutes(self, value):
        if not 5 <= value <= 480:
            raise ValidationError("La durée doit être comprise entre 5 minutes et 8 heures.")
        return value

    def validate(self, attrs):
        if attrs.pop("generate_jitsi", False):
            attrs["url"] = f"https://meet.jit.si/EduSecure-{secrets.token_urlsafe(12)}"
        url = attrs.get("url", getattr(self.instance, "url", ""))
        if not url:
            raise ValidationError({"url": "Indiquez le lien de la visioconférence ou générez un lien Jitsi."})
        _https(url, "url")
        _https(attrs.get("recording_url", ""), "recording_url")
        if "title" in attrs and not attrs["title"].strip():
            raise ValidationError({"title": "Donnez un titre à la séance."})
        return attrs

    def to_representation(self, instance):
        data = super().to_representation(instance)
        user = self.context["request"].user
        # Le lien n'est donné aux élèves et aux parents qu'au moment de rejoindre (présence enregistrée).
        if not (is_staff(user) or user.role == Role.TEACHER):
            data["url"] = None
        return data

    def get_starts_at_input(self, obj):
        """Valeur pour un champ datetime-local, dans le fuseau du serveur (celui qui lit la saisie)."""
        return timezone.localtime(obj.starts_at).strftime("%Y-%m-%dT%H:%M")

    def get_ends_at(self, obj):
        return obj.starts_at + timedelta(minutes=obj.duration_minutes)

    def get_status(self, obj):
        now = timezone.now()
        if now < obj.starts_at - EARLY:
            return "à venir"
        if is_joinable(obj, now):
            return "en cours"
        return "terminée"

    def get_joinable(self, obj):
        user = self.context["request"].user
        if is_staff(user) or user.role == Role.TEACHER:
            return True
        return user.role == Role.STUDENT and is_joinable(obj)

    def get_join_count(self, obj):
        return obj.joins.count()


def visible_sessions(user):
    qs = VirtualSession.objects.filter(course__in=visible_courses(user)).select_related("course__school_class")
    if not (is_staff(user) or user.role == Role.TEACHER):
        qs = qs.filter(is_visible=True)
    return qs


def notify_session(session, title):
    if not (session.is_visible and session.course.is_published):
        return
    students = session.course.school_class.students.filter(is_active=True)
    users = [u for s in students for u in family_of(s)]
    when = timezone.localtime(session.starts_at).strftime("%d/%m/%Y à %H:%M")
    link = f"/cours/{session.course_id}/visio"
    notify(users, f"{title} : {session.title}", f"{session.course.title} · le {when}", link)


def withdraw_notifications(session, title=None):
    """Retire les notifications d'une séance supprimée, masquée ou déplacée (pas de doublons ni d'annonce périmée)."""
    title = title or session.title
    titles = [f"{prefix} : {title}" for prefix in ("Classe virtuelle", "Classe virtuelle déplacée")]
    Notification.objects.filter(link=f"/cours/{session.course_id}/visio", title__in=titles).delete()


class VirtualSessionViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = VirtualSessionSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = visible_sessions(self.request.user)
        if (course := self.request.query_params.get("course")) and course.isdigit():
            qs = qs.filter(course_id=course)
        if self.request.query_params.get("upcoming") == "1":
            qs = qs.filter(starts_at__gte=timezone.now() - timedelta(hours=8))
        return qs

    def _check(self, course):
        if not can_edit(self.request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction planifie les classes virtuelles.")

    def perform_create(self, serializer):
        course = serializer.validated_data["course"]
        if not visible_courses(self.request.user).filter(pk=course.pk).exists():
            raise PermissionDenied("Vous n'avez pas accès à ce cours.")
        self._check(course)
        serializer.validated_data["created_by"] = self.request.user
        super().perform_create(serializer)
        notify_session(serializer.instance, "Classe virtuelle")

    def perform_update(self, serializer):
        self._check(serializer.instance.course)
        serializer.validated_data.pop("course", None)
        old = serializer.instance
        starts, visible, title = old.starts_at, old.is_visible, old.title
        super().perform_update(serializer)
        session = serializer.instance
        moved = starts != session.starts_at or title != session.title
        if not session.is_visible:
            withdraw_notifications(session, title)
        elif not visible:
            notify_session(session, "Classe virtuelle")
        elif moved:
            withdraw_notifications(session, title)
            notify_session(session, "Classe virtuelle déplacée" if starts != session.starts_at else "Classe virtuelle")

    def perform_destroy(self, instance):
        self._check(instance.course)
        withdraw_notifications(instance)
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def join(self, request, pk=None):
        """Renvoie le lien et enregistre la présence. Les élèves rejoignent 15 min avant jusqu'à la fin."""
        session = self.get_object()
        user = request.user
        team = is_staff(user) or user.role == Role.TEACHER
        if user.role == Role.PARENT:
            raise PermissionDenied("Les parents ne rejoignent pas les classes virtuelles.")
        if not team and not is_joinable(session):
            raise ValidationError(
                {"detail": "La classe virtuelle n'est pas ouverte : on peut la rejoindre 15 minutes avant le début."}
            )
        join, created = SessionJoin.objects.get_or_create(session=session, user=user)
        if not created:
            join.save(update_fields=["last_joined_at"])
        if created:
            log_action(
                request, AuditAction.CREATE, target=session, details={"action": "connexion à la classe virtuelle"}
            )
        return Response({"url": session.url})

    @action(detail=True, methods=["get"])
    def attendance(self, request, pk=None):
        """Présences : élèves de la classe connectés ou non (équipe pédagogique)."""
        session = self.get_object()
        if not (is_staff(request.user) or request.user.role == Role.TEACHER):
            raise PermissionDenied("Réservé à l'équipe pédagogique.")
        joins = {j.user_id: j for j in session.joins.all()}
        rows = []
        for s in session.course.school_class.students.filter(is_active=True).order_by("last_name", "first_name"):
            j = joins.get(s.user_id) if s.user_id else None
            rows.append(
                {
                    "student": s.id,
                    "name": f"{s.last_name} {s.first_name}",
                    "joined": j is not None,
                    "first_joined_at": j.first_joined_at if j else None,
                }
            )
        return Response({"session": session.id, "students": rows})
