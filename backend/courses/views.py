from django.db import transaction
from django.http import FileResponse, Http404
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from accounts.models import Role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action
from documents.validation import RejectedUploadLogMixin
from notifications.models import Notification
from notifications.services import notify
from school.views import visible_classes

from .access import can_edit, is_staff, sees_hidden, student_of, visible_courses
from .models import Completion, Course, Resource, Section
from .serializers import (
    CourseDetailSerializer,
    CourseSerializer,
    ResourceSerializer,
    SectionSerializer,
    course_progress,
)


class CourseWritePermission(BasePermission):
    """Lecture pour tous (filtrée) ; écriture pour la direction et les enseignants (contrôle fin dans la vue)."""

    message = "Action réservée aux enseignants et à la direction."

    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return is_staff(request.user) or request.user.role == Role.TEACHER


def notify_students(course, title, link):
    """Prévient les élèves de la classe d'un nouveau contenu (seulement si le cours est publié)."""
    if not course.is_published:
        return
    users = [s.user for s in course.school_class.students.filter(is_active=True).select_related("user") if s.user_id]
    notify(users, title, f"{course.title} · {course.school_class.name}", link)


def withdraw_notifications(resource):
    """Une ressource masquée ou supprimée ne doit plus apparaître dans les notifications des élèves."""
    Notification.objects.filter(
        link=f"/cours/{resource.section.course_id}", title=f"Nouveau contenu : {resource.title}"[:150]
    ).delete()


def _move(queryset, obj, direction):
    """Échange la position d'un élément avec son voisin (haut ou bas)."""
    items = list(queryset)
    index = next(i for i, item in enumerate(items) if item.pk == obj.pk)
    other = index - 1 if direction == "up" else index + 1
    if 0 <= other < len(items):
        items[index], items[other] = items[other], items[index]
    with transaction.atomic():
        for position, item in enumerate(items, start=1):
            if item.position != position:
                item.position = position
                item.save(update_fields=["position"])


class CourseViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    permission_classes = [CourseWritePermission]

    def get_queryset(self):
        qs = visible_courses(self.request.user)
        params = self.request.query_params
        if (school_class := params.get("school_class")) and school_class.isdigit():
            qs = qs.filter(school_class_id=school_class)
        if params.get("mine") == "1" and self.request.user.role == Role.TEACHER:
            qs = qs.filter(teacher__user=self.request.user)
        return qs

    def get_serializer_class(self):
        return CourseDetailSerializer if self.action == "retrieve" else CourseSerializer

    def perform_create(self, serializer):
        user = self.request.user
        school_class = serializer.validated_data["school_class"]
        if not is_staff(user):
            if not visible_classes(user).filter(pk=school_class.pk).exists():
                raise PermissionDenied("Vous n'enseignez pas dans cette classe.")
            # Un enseignant crée toujours le cours à son nom.
            serializer.validated_data["teacher"] = user.teacher_profile
        if Course.objects.filter(school_class=school_class, subject=serializer.validated_data["subject"]).exists():
            raise ValidationError({"subject": "Cette classe a déjà un cours pour cette matière."})
        instance = serializer.save()
        log_action(self.request, AuditAction.CREATE, target=instance)

    def perform_update(self, serializer):
        course = serializer.instance
        if not can_edit(self.request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction peut modifier ce cours.")
        if not is_staff(self.request.user):
            serializer.validated_data.pop("teacher", None)
        was_published = course.is_published
        super().perform_update(serializer)
        if not was_published and serializer.instance.is_published:
            notify_students(serializer.instance, "Nouveau cours en ligne", f"/cours/{course.pk}")

    def perform_destroy(self, instance):
        if not is_staff(self.request.user):
            raise PermissionDenied("Seule la direction peut supprimer un cours.")
        super().perform_destroy(instance)

    @action(detail=True, methods=["get"])
    def progress(self, request, pk=None):
        """Avancement de chaque élève de la classe (équipe pédagogique seulement)."""
        course = self.get_object()
        if not sees_hidden(request.user, course):
            raise PermissionDenied("Réservé à l'équipe pédagogique.")
        students = course.school_class.students.filter(is_active=True).order_by("last_name", "first_name")
        rows = [
            {"student": s.id, "name": f"{s.last_name} {s.first_name}", **course_progress(course, s)} for s in students
        ]
        return Response({"course": course.id, "students": rows})


class SectionViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = SectionSerializer
    permission_classes = [CourseWritePermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = Section.objects.filter(course__in=visible_courses(self.request.user)).select_related("course")
        if not (is_staff(self.request.user) or self.request.user.role == Role.TEACHER):
            qs = qs.filter(is_visible=True)
        return qs

    def _check(self, course):
        if not can_edit(self.request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction peut modifier ce cours.")

    def perform_create(self, serializer):
        course = serializer.validated_data["course"]
        if not visible_courses(self.request.user).filter(pk=course.pk).exists():
            raise PermissionDenied("Cours introuvable.")
        self._check(course)
        super().perform_create(serializer)

    def perform_update(self, serializer):
        self._check(serializer.instance.course)
        super().perform_update(serializer)

    def perform_destroy(self, instance):
        self._check(instance.course)
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        section = self.get_object()
        self._check(section.course)
        direction = request.data.get("direction")
        _move(section.course.sections.order_by("position", "id"), section, direction)
        log_action(
            request, AuditAction.UPDATE, target=section, details={"action": "déplacement", "sens": str(direction)}
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class ResourceViewSet(RejectedUploadLogMixin, AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = ResourceSerializer
    permission_classes = [CourseWritePermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        # Télécharger et marquer comme terminé : tout utilisateur qui voit la ressource.
        if self.action in ("download", "complete"):
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        user = self.request.user
        qs = Resource.objects.filter(section__course__in=visible_courses(user)).select_related(
            "section__course__teacher", "section__course__school_class"
        )
        if not (is_staff(user) or user.role == Role.TEACHER):
            qs = qs.filter(is_visible=True, section__is_visible=True)
        return qs

    def _check(self, course):
        if not can_edit(self.request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction peut modifier ce cours.")

    def perform_create(self, serializer):
        section = serializer.validated_data["section"]
        if not visible_courses(self.request.user).filter(pk=section.course_id).exists():
            raise PermissionDenied("Cours introuvable.")
        self._check(section.course)
        instance = serializer.save(created_by=self.request.user)
        details = {"fichier": instance.original_name, "taille": instance.size} if instance.file else {}
        log_action(self.request, AuditAction.CREATE, target=instance, details=details)
        if instance.is_visible and section.is_visible:
            notify_students(section.course, f"Nouveau contenu : {instance.title}", f"/cours/{section.course_id}")

    def perform_update(self, serializer):
        self._check(serializer.instance.section.course)
        super().perform_update(serializer)
        if not serializer.instance.is_visible:
            withdraw_notifications(serializer.instance)

    def perform_destroy(self, instance):
        self._check(instance.section.course)
        withdraw_notifications(instance)
        super().perform_destroy(instance)

    @action(detail=True, methods=["post"])
    def move(self, request, pk=None):
        resource = self.get_object()
        self._check(resource.section.course)
        direction = request.data.get("direction")
        _move(resource.section.resources.order_by("position", "id"), resource, direction)
        log_action(
            request, AuditAction.UPDATE, target=resource, details={"action": "déplacement", "sens": str(direction)}
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def complete(self, request, pk=None):
        """L'élève coche (ou décoche) une ressource comme terminée."""
        resource = self.get_object()
        student = student_of(request.user)
        if student is None:
            raise PermissionDenied("Seuls les élèves suivent leur progression.")
        done = request.data.get("done", True) not in (False, "false", "0", 0)
        if done:
            Completion.objects.get_or_create(resource=resource, student=student)
        else:
            Completion.objects.filter(resource=resource, student=student).delete()
        return Response({"completed": done, "progress": course_progress(resource.section.course, student)})

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        try:
            resource = self.get_object()
        except Http404:
            existing = Resource.objects.filter(pk=pk).first() if str(pk).isdigit() else None
            if existing is not None:
                log_action(request, AuditAction.ACCESS_DENIED, target=existing, details={"action": "téléchargement"})
            raise
        if resource.kind != Resource.Kind.FILE or not resource.file:
            raise Http404
        log_action(request, AuditAction.DOWNLOAD, target=resource)
        # Les PDF, images, sons et vidéos s'ouvrent dans le navigateur ; le reste est téléchargé.
        inline = (
            resource.content_type.startswith(("image/", "audio/", "video/"))
            or resource.content_type == "application/pdf"
        )
        response = FileResponse(
            resource.file.open("rb"),
            as_attachment=not inline,
            filename=resource.original_name,
            content_type=resource.content_type,
        )
        response["X-Content-Type-Options"] = "nosniff"
        response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self'"
        response["Cache-Control"] = "private, no-store"
        return response
