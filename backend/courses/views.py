from decimal import Decimal, InvalidOperation

from django.core.files.base import ContentFile
from django.db import transaction
from django.http import FileResponse, Http404, HttpResponse
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, BasePermission, IsAuthenticated
from rest_framework.response import Response

from academics.models import Grade
from accounts.models import Role
from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action
from documents.validation import RejectedUploadLogMixin, log_rejected_upload
from notifications.models import Notification
from notifications.services import family_of, notify
from school.views import visible_classes

from . import quiz as quiz_rules
from .access import can_edit, is_staff, sees_hidden, student_of, visible_courses
from .gradebook import build_gradebook, gradebook_csv
from .models import Assignment, Attempt, Completion, Course, Question, Quiz, Resource, Section, Submission
from .serializers import (
    AssignmentSerializer,
    AttemptSerializer,
    CourseDetailSerializer,
    CourseSerializer,
    QuestionSerializer,
    QuizSerializer,
    ResourceSerializer,
    SectionSerializer,
    SubmissionSerializer,
    course_progress,
)
from .transfer import attachment, export_course, import_course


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

    @action(detail=True, methods=["get"])
    def gradebook(self, request, pk=None):
        """Carnet de notes du cours ; `?export=csv` pour le télécharger (journalisé)."""
        course = self.get_object()
        if not sees_hidden(request.user, course):
            raise PermissionDenied("Réservé à l'équipe pédagogique.")
        data = build_gradebook(course)
        if request.query_params.get("export") == "csv":
            log_action(request, AuditAction.DOWNLOAD, target=course, details={"export": "carnet de notes (CSV)"})
            return gradebook_csv(course, data)
        return Response(data)

    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        """Archive ZIP du contenu du cours (sans aucune donnée d'élève)."""
        course = self.get_object()
        if not can_edit(request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction exporte un cours.")
        data = export_course(course)
        log_action(request, AuditAction.DOWNLOAD, target=course, details={"action": "export du cours (archive .zip)"})
        response = HttpResponse(data, content_type="application/zip")
        response["Content-Disposition"] = attachment(f"cours-{course.title}", "zip")
        response["Cache-Control"] = "private, no-store"
        return response

    @action(detail=True, methods=["post"], url_path="import")
    def import_archive(self, request, pk=None):
        """Ajoute à ce cours le contenu d'une archive exportée (devoirs et quiz importés masqués)."""
        course = self.get_object()
        if not can_edit(request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction importe dans un cours.")
        uploaded = request.FILES.get("archive")
        if uploaded is None:
            raise ValidationError({"archive": "Choisissez une archive de cours (.zip)."})
        counts = import_course(course, uploaded, request.user)
        log_action(request, AuditAction.CREATE, target=course, details={"action": "import de cours", **counts})
        return Response(counts, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path="copy-from")
    def copy_from(self, request, pk=None):
        """Copie dans ce cours le contenu d'un autre cours (par exemple d'une autre classe du même niveau)."""
        course = self.get_object()
        if not can_edit(request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction modifie ce cours.")
        source_id = str(request.data.get("source", ""))
        source = visible_courses(request.user).filter(pk=source_id).first() if source_id.isdigit() else None
        if source is None or source.pk == course.pk or not can_edit(request.user, source):
            raise ValidationError({"source": "Choisissez un autre de vos cours."})
        archive = ContentFile(export_course(source), name="copie.zip")
        counts = import_course(course, archive, request.user)
        if any(counts.values()):
            log_action(
                request,
                AuditAction.CREATE,
                target=course,
                details={"action": f"copie du cours n° {source.pk}", **counts},
            )
        return Response(counts, status=status.HTTP_201_CREATED)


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


def _file_response(obj):
    inline = obj.content_type.startswith(("image/", "audio/", "video/")) or obj.content_type == "application/pdf"
    response = FileResponse(
        obj.file.open("rb"), as_attachment=not inline, filename=obj.original_name, content_type=obj.content_type
    )
    response["X-Content-Type-Options"] = "nosniff"
    response["Content-Security-Policy"] = "default-src 'none'; img-src 'self'; media-src 'self'; object-src 'self'"
    response["Cache-Control"] = "private, no-store"
    return response


def visible_assignments(user):
    qs = Assignment.objects.filter(section__course__in=visible_courses(user)).select_related(
        "section__course__school_class", "section__course__teacher"
    )
    if not (is_staff(user) or user.role == Role.TEACHER):
        qs = qs.filter(is_visible=True, section__is_visible=True)
    return qs


class AssignmentViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """Devoirs d'un cours. Création et correction : l'enseignant responsable ou la direction."""

    serializer_class = AssignmentSerializer
    permission_classes = [CourseWritePermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = visible_assignments(self.request.user).prefetch_related("submissions__student")
        if (course := self.request.query_params.get("course")) and course.isdigit():
            qs = qs.filter(section__course_id=course)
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
        log_action(self.request, AuditAction.CREATE, target=instance)
        if instance.is_visible and section.is_visible:
            due = timezone.localtime(instance.due_at).strftime("%d/%m/%Y %H:%M")
            notify_students(
                section.course, f"Nouveau devoir : {instance.title} (à rendre le {due})", self._link(instance)
            )

    @staticmethod
    def _link(assignment):
        return f"/cours/{assignment.section.course_id}/devoir/{assignment.pk}"

    def perform_update(self, serializer):
        self._check(serializer.instance.section.course)
        super().perform_update(serializer)
        if not serializer.instance.is_visible:
            Notification.objects.filter(
                link=self._link(serializer.instance), title__startswith="Nouveau devoir"
            ).delete()

    def perform_destroy(self, instance):
        # La note éventuelle reste dans le carnet de notes (l'évaluation liée n'est pas supprimée).
        self._check(instance.section.course)
        Notification.objects.filter(link=self._link(instance), title__startswith="Nouveau devoir").delete()
        super().perform_destroy(instance)

    @action(detail=True, methods=["get"])
    def submissions(self, request, pk=None):
        """Tous les élèves de la classe, avec leur rendu éventuel (équipe pédagogique)."""
        assignment = self.get_object()
        course = assignment.section.course
        if not sees_hidden(request.user, course):
            raise PermissionDenied("Réservé à l'équipe pédagogique.")
        by_student = {s.student_id: s for s in assignment.submissions.all()}
        rows = []
        for student in course.school_class.students.filter(is_active=True).order_by("last_name", "first_name"):
            sub = by_student.get(student.id)
            rows.append(
                {
                    "student": student.id,
                    "name": f"{student.last_name} {student.first_name}",
                    "submission": SubmissionSerializer(sub, context={"request": request}).data if sub else None,
                }
            )
        return Response({"assignment": assignment.id, "can_grade": can_edit(request.user, course), "students": rows})


class SubmissionViewSet(viewsets.ReadOnlyModelViewSet):
    """Rendus de devoirs. L'élève rend (et peut remplacer son rendu avant correction) ; l'enseignant corrige."""

    serializer_class = SubmissionSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Submission.objects.select_related("assignment__section__course__teacher", "student")
        courses = visible_courses(user)
        qs = qs.filter(assignment__section__course__in=courses)
        if user.role == Role.STUDENT:
            qs = qs.filter(student__user=user)
        elif user.role == Role.PARENT:
            qs = qs.filter(student__parents=user)
        elif not (is_staff(user) or user.role == Role.TEACHER):
            qs = qs.none()
        if (assignment := self.request.query_params.get("assignment")) and assignment.isdigit():
            qs = qs.filter(assignment_id=assignment)
        return qs

    def create(self, request, *args, **kwargs):
        student = student_of(request.user)
        if student is None:
            raise PermissionDenied("Seuls les élèves rendent des devoirs.")
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            log_rejected_upload(request, serializer)
            raise ValidationError(serializer.errors)
        assignment = serializer.validated_data["assignment"]
        if not visible_assignments(request.user).filter(pk=assignment.pk).exists():
            raise PermissionDenied("Devoir introuvable.")
        now = timezone.now()
        if now > assignment.due_at and not assignment.allow_late:
            raise ValidationError({"detail": "La date limite est passée : ce devoir n'accepte plus de rendu."})
        existing = Submission.objects.filter(assignment=assignment, student=student).first()
        if existing and existing.graded_at:
            raise ValidationError({"detail": "Votre devoir a déjà été corrigé : il ne peut plus être modifié."})
        fields = {"text": serializer.validated_data.get("text", ""), "submitted_at": now, **serializer.file_fields()}
        changes = []
        if existing:
            old_file = existing.file.name
            previous_text = existing.text
            remove = str(request.data.get("remove_file", "")).lower() in ("true", "1", "on")
            if "file" not in serializer.validated_data and remove:
                fields.update(file="", original_name="", content_type="", size=0, sha256="")
            for key, value in fields.items():
                setattr(existing, key, value)
            if serializer.validated_data.get("file"):
                existing.file = serializer.validated_data["file"]
            existing.save()
            if old_file and old_file != existing.file.name:
                existing.file.storage.delete(old_file)
            if serializer.validated_data.get("file"):
                changes.append("fichier remplacé" if old_file else "fichier ajouté")
            elif old_file and not existing.file:
                changes.append("fichier retiré")
            if fields["text"] != previous_text:
                changes.append("texte modifié")
            submission, action_name = existing, AuditAction.UPDATE
        else:
            submission = Submission.objects.create(
                assignment=assignment, student=student, file=serializer.validated_data.get("file") or "", **fields
            )
            action_name = AuditAction.CREATE
        log_action(
            request,
            action_name,
            target=submission,
            details={
                **({"fichier": submission.original_name} if submission.file else {}),
                **({"action": ", ".join(changes)} if changes else {}),
            },
        )
        return Response(self.get_serializer(submission).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def grade(self, request, pk=None):
        submission = self.get_object()
        assignment = submission.assignment
        if not can_edit(request.user, assignment.section.course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction corrige ce devoir.")
        raw = request.data.get("score")
        feedback = str(request.data.get("feedback", ""))[:5000]
        score = None
        if raw not in (None, ""):
            try:
                score = Decimal(str(raw).replace(",", "."))
            except InvalidOperation:
                raise ValidationError({"score": "Note invalide."}) from None
            if score < 0 or score > assignment.max_score:
                raise ValidationError({"score": f"La note doit être entre 0 et {assignment.max_score:g}."})
        submission.score = score
        submission.feedback = feedback
        submission.graded_at = timezone.now()
        submission.graded_by = request.user
        submission.save()
        log_action(request, AuditAction.UPDATE, target=submission, details={"note": str(score), "action": "correction"})
        if assignment.evaluation_id and score is not None:
            # Report dans le carnet de notes : la notification « nouvelle note » part avec.
            Grade.objects.update_or_create(
                evaluation=assignment.evaluation,
                student=submission.student,
                defaults={"score": score, "is_absent": False, "comment": feedback[:255]},
            )
        else:
            notify(
                family_of(submission.student),
                f"Devoir corrigé : {assignment.title}",
                f"{submission.student}" + (f" : {score:g}/{assignment.max_score:g}" if score is not None else ""),
                f"/cours/{assignment.section.course_id}/devoir/{assignment.pk}",
            )
        return Response(self.get_serializer(submission).data)

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        try:
            submission = self.get_object()
        except Http404:
            existing = Submission.objects.filter(pk=pk).first() if str(pk).isdigit() else None
            if existing is not None:
                log_action(request, AuditAction.ACCESS_DENIED, target=existing, details={"action": "téléchargement"})
            raise
        if not submission.file:
            raise Http404
        log_action(request, AuditAction.DOWNLOAD, target=submission)
        return _file_response(submission)


def visible_quizzes(user):
    qs = Quiz.objects.filter(section__course__in=visible_courses(user)).select_related(
        "section__course__school_class", "section__course__teacher"
    )
    if not (is_staff(user) or user.role == Role.TEACHER):
        qs = qs.filter(is_visible=True, section__is_visible=True)
    return qs


def _check_edit(user, course):
    if not can_edit(user, course):
        raise PermissionDenied("Seul l'enseignant responsable ou la direction peut modifier ce cours.")


class QuizViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    serializer_class = QuizSerializer
    permission_classes = [CourseWritePermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_permissions(self):
        if self.action == "start":
            return [IsAuthenticated()]
        return super().get_permissions()

    def get_queryset(self):
        qs = visible_quizzes(self.request.user)
        if (course := self.request.query_params.get("course")) and course.isdigit():
            qs = qs.filter(section__course_id=course)
        return qs

    @staticmethod
    def _link(quiz):
        return f"/cours/{quiz.section.course_id}/quiz/{quiz.pk}"

    def perform_create(self, serializer):
        section = serializer.validated_data["section"]
        if not visible_courses(self.request.user).filter(pk=section.course_id).exists():
            raise PermissionDenied("Cours introuvable.")
        _check_edit(self.request.user, section.course)
        instance = serializer.save(created_by=self.request.user)
        log_action(self.request, AuditAction.CREATE, target=instance)

    def perform_update(self, serializer):
        quiz = serializer.instance
        _check_edit(self.request.user, quiz.section.course)
        was_visible = quiz.is_visible
        super().perform_update(serializer)
        quiz.refresh_from_db()
        # Les élèves sont prévenus quand le quiz devient visible (on le prépare masqué, puis on l'ouvre).
        if not was_visible and quiz.is_visible and quiz.questions.exists():
            notify_students(quiz.section.course, f"Nouveau quiz : {quiz.title}", self._link(quiz))
        if not quiz.is_visible:
            Notification.objects.filter(link=self._link(quiz), title__startswith="Nouveau quiz").delete()

    def perform_destroy(self, instance):
        _check_edit(self.request.user, instance.section.course)
        Notification.objects.filter(link=self._link(instance), title__startswith="Nouveau quiz").delete()
        super().perform_destroy(instance)

    @action(detail=True, methods=["get"])
    def questions(self, request, pk=None):
        """Questions avec les bonnes réponses : équipe pédagogique seulement."""
        quiz = self.get_object()
        if not sees_hidden(request.user, quiz.section.course):
            raise PermissionDenied("Réservé à l'équipe pédagogique.")
        data = QuestionSerializer(quiz.questions.prefetch_related("choices"), many=True).data
        return Response({"locked": quiz.attempts.exists(), "questions": data})

    @action(detail=True, methods=["get"])
    def results(self, request, pk=None):
        quiz = self.get_object()
        course = quiz.section.course
        if not sees_hidden(request.user, course):
            raise PermissionDenied("Réservé à l'équipe pédagogique.")
        rows = []
        for student in course.school_class.students.filter(is_active=True).order_by("last_name", "first_name"):
            attempts = [a for a in quiz.attempts.all() if a.student_id == student.id and a.submitted_at]
            best = max(attempts, key=lambda a: a.score or 0, default=None)
            rows.append(
                {
                    "student": student.id,
                    "name": f"{student.last_name} {student.first_name}",
                    "attempts": len(attempts),
                    "best_score": best.score if best else None,
                    "best_attempt": best.id if best else None,
                }
            )
        return Response({"quiz": quiz.id, "max_score": quiz.max_score, "students": rows})

    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        """Commence (ou reprend) une tentative."""
        quiz = self.get_object()
        student = student_of(request.user)
        if student is None:
            raise PermissionDenied("Seuls les élèves passent les quiz.")
        current = quiz.attempts.filter(student=student, submitted_at__isnull=True).first()
        if current and not quiz_rules.is_expired(current):
            return Response(AttemptSerializer(current, context={"request": request}).data)
        if current:
            _expire(current)
        if not quiz_rules.is_open(quiz):
            raise ValidationError({"detail": "Ce quiz n'est pas ouvert en ce moment."})
        if not quiz.questions.exists():
            raise ValidationError({"detail": "Ce quiz ne contient encore aucune question."})
        if quiz_rules.attempts_left(quiz, student) == 0:
            raise ValidationError({"detail": "Vous avez utilisé toutes vos tentatives."})
        attempt = quiz_rules.start_attempt(quiz, student)
        log_action(request, AuditAction.CREATE, target=attempt, details={"action": "début du quiz"})
        return Response(AttemptSerializer(attempt, context={"request": request}).data, status=status.HTTP_201_CREATED)


def _expire(attempt):
    """Temps dépassé sans envoi : la tentative est close avec les réponses déjà enregistrées."""
    quiz_rules.grade_attempt(attempt, attempt.answers or {})
    attempt.expired = True
    attempt.save(update_fields=["expired"])
    quiz_rules.sync_grade(attempt.quiz, attempt.student)


class QuestionViewSet(viewsets.ModelViewSet):
    """Questions d'un quiz (équipe pédagogique). Verrouillées dès qu'un élève a commencé le quiz."""

    serializer_class = QuestionSerializer
    permission_classes = [CourseWritePermission]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        user = self.request.user
        if not (is_staff(user) or user.role == Role.TEACHER):
            return Question.objects.none()
        return Question.objects.filter(quiz__in=visible_quizzes(user)).prefetch_related("choices")

    def _check(self, quiz):
        _check_edit(self.request.user, quiz.section.course)
        if quiz.attempts.exists():
            raise ValidationError({"detail": "Des élèves ont déjà commencé ce quiz : ses questions ne changent plus."})

    def perform_create(self, serializer):
        quiz = serializer.validated_data["quiz"]
        if not visible_quizzes(self.request.user).filter(pk=quiz.pk).exists():
            raise PermissionDenied("Quiz introuvable.")
        self._check(quiz)
        instance = serializer.save()
        log_action(self.request, AuditAction.CREATE, target=instance)

    def perform_update(self, serializer):
        self._check(serializer.instance.quiz)
        instance = serializer.save()
        log_action(self.request, AuditAction.UPDATE, target=instance)

    def perform_destroy(self, instance):
        self._check(instance.quiz)
        log_action(self.request, AuditAction.DELETE, target=instance)
        instance.delete()


class AttemptViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AttemptSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        qs = Attempt.objects.filter(quiz__in=visible_quizzes(user)).select_related("quiz__section__course", "student")
        if user.role == Role.STUDENT:
            qs = qs.filter(student__user=user)
        elif user.role == Role.PARENT:
            qs = qs.filter(student__parents=user, submitted_at__isnull=False)
        elif not (is_staff(user) or user.role == Role.TEACHER):
            qs = qs.none()
        if (quiz := self.request.query_params.get("quiz")) and quiz.isdigit():
            qs = qs.filter(quiz_id=quiz)
        return qs

    def retrieve(self, request, *args, **kwargs):
        attempt = self.get_object()
        if attempt.submitted_at is None and quiz_rules.is_expired(attempt):
            _expire(attempt)
        return Response(self.get_serializer(attempt).data)

    @action(detail=True, methods=["post"])
    def autosave(self, request, pk=None):
        """Enregistre les réponses en cours (sauvegarde automatique), sans terminer."""
        attempt = self._own_open_attempt()
        answers = request.data.get("answers")
        if not isinstance(answers, dict):
            raise ValidationError({"answers": "Format de réponses invalide."})
        attempt.answers = _clean_answers(attempt, answers)
        attempt.save(update_fields=["answers"])
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    def submit(self, request, pk=None):
        attempt = self._own_open_attempt()
        answers = request.data.get("answers")
        if not isinstance(answers, dict):
            raise ValidationError({"answers": "Format de réponses invalide."})
        quiz_rules.grade_attempt(attempt, _clean_answers(attempt, answers))
        quiz_rules.sync_grade(attempt.quiz, attempt.student)
        log_action(
            request, AuditAction.UPDATE, target=attempt, details={"action": "quiz terminé", "note": str(attempt.score)}
        )
        return Response(self.get_serializer(attempt).data)

    def _own_open_attempt(self):
        attempt = self.get_object()
        if student_of(self.request.user) is None or attempt.student.user_id != self.request.user.id:
            raise PermissionDenied("Ce n'est pas votre tentative.")
        if attempt.submitted_at is not None:
            raise ValidationError({"detail": "Cette tentative est déjà terminée."})
        if quiz_rules.is_expired(attempt):
            _expire(attempt)
            raise ValidationError({"detail": "Le temps est écoulé : vos réponses enregistrées ont été corrigées."})
        return attempt


def _clean_answers(attempt, answers):
    """Ne garde que les questions de la tentative, sous une forme simple (liste d'identifiants ou texte court)."""
    allowed = {str(q) for q in attempt.question_order}
    clean = {}
    for key, value in answers.items():
        if key not in allowed:
            continue
        if isinstance(value, list):
            clean[key] = [int(v) for v in value if str(v).isdigit()][:50]
        elif isinstance(value, int) or (isinstance(value, str) and value.isdigit() and len(value) < 12):
            clean[key] = [int(value)]
        elif isinstance(value, str):
            clean[key] = value[:500]
    return clean
