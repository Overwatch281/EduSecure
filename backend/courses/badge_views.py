"""API des badges et certificats."""

import segno
from django.conf import settings
from django.http import Http404
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import AnonRateThrottle
from rest_framework.views import APIView

from accounts.models import Role
from audit.models import AuditAction
from audit.services import log_action
from school.views import visible_students

from .access import can_edit, is_staff, student_of, visible_courses
from .badges import award, evaluate_all, withdraw_notifications
from .models import Badge, BadgeAward, Course


class BadgeSerializer(serializers.ModelSerializer):
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all())
    criterion_label = serializers.CharField(source="get_criterion_display", read_only=True)
    earned = serializers.SerializerMethodField()
    award_count = serializers.SerializerMethodField()

    class Meta:
        model = Badge
        fields = [
            "id",
            "course",
            "name",
            "description",
            "icon",
            "criterion",
            "criterion_label",
            "threshold",
            "is_certificate",
            "earned",
            "award_count",
        ]

    def validate(self, attrs):
        criterion = attrs.get("criterion", getattr(self.instance, "criterion", Badge.Criterion.COMPLETION))
        threshold = attrs.get("threshold", getattr(self.instance, "threshold", None))
        if criterion == Badge.Criterion.AVERAGE:
            if threshold is None or not (0 <= threshold <= 20):
                raise ValidationError({"threshold": "Indiquez une moyenne entre 0 et 20."})
        else:
            attrs["threshold"] = None
        if "name" in attrs and not attrs["name"].strip():
            raise ValidationError({"name": "Donnez un nom au badge."})
        return attrs

    def get_earned(self, obj):
        """Pour un élève : obtenu ou non. Pour un parent : les prénoms des enfants qui l'ont obtenu."""
        user = self.context["request"].user
        if user.role == Role.STUDENT:
            student = student_of(user)
            return bool(student and any(a.student_id == student.id for a in obj.awards.all()))
        if user.role == Role.PARENT:
            ids = set(visible_students(user).values_list("id", flat=True))
            return [a.student.first_name for a in obj.awards.all() if a.student_id in ids]
        return None

    def get_award_count(self, obj):
        return len(obj.awards.all())


class AwardSerializer(serializers.ModelSerializer):
    badge = BadgeSerializer(read_only=True)
    student_name = serializers.SerializerMethodField()
    course_title = serializers.CharField(source="badge.course.title", read_only=True)
    class_name = serializers.CharField(source="badge.course.school_class.name", read_only=True)
    teacher_name = serializers.SerializerMethodField()
    awarded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = BadgeAward
        fields = [
            "id",
            "badge",
            "student",
            "student_name",
            "course_title",
            "class_name",
            "teacher_name",
            "awarded_at",
            "awarded_by_name",
            "code",
        ]

    def get_student_name(self, obj):
        return f"{obj.student.first_name} {obj.student.last_name}"

    def get_teacher_name(self, obj):
        teacher = obj.badge.course.teacher
        return teacher.user.get_full_name() if teacher else None

    def get_awarded_by_name(self, obj):
        return obj.awarded_by.get_full_name() if obj.awarded_by else None


class BadgeViewSet(viewsets.ModelViewSet):
    serializer_class = BadgeSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = Badge.objects.filter(course__in=visible_courses(self.request.user)).prefetch_related("awards__student")
        if (course := self.request.query_params.get("course")) and course.isdigit():
            qs = qs.filter(course_id=course)
        return qs

    def _check(self, course):
        if not can_edit(self.request.user, course):
            raise PermissionDenied("Seul l'enseignant responsable ou la direction gère les badges.")

    def perform_create(self, serializer):
        course = serializer.validated_data["course"]
        if not visible_courses(self.request.user).filter(pk=course.pk).exists():
            raise PermissionDenied("Vous n'avez pas accès à ce cours.")
        self._check(course)
        badge = serializer.save()
        log_action(self.request, AuditAction.CREATE, target=badge)
        evaluate_all(badge)

    def perform_update(self, serializer):
        self._check(serializer.instance.course)
        serializer.validated_data.pop("course", None)
        badge = serializer.save()
        log_action(self.request, AuditAction.UPDATE, target=badge)
        evaluate_all(badge)

    def perform_destroy(self, instance):
        self._check(instance.course)
        withdraw_notifications(instance)
        log_action(self.request, AuditAction.DELETE, target=instance)
        instance.delete()

    @action(detail=True, methods=["get"])
    def awards(self, request, pk=None):
        badge = self.get_object()
        if not (is_staff(request.user) or request.user.role == Role.TEACHER):
            raise PermissionDenied("Réservé à l'équipe pédagogique.")
        awards = badge.awards.select_related("student", "awarded_by", "badge__course__teacher__user")
        return Response(AwardSerializer(awards, many=True, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def grant(self, request, pk=None):
        """Attribution manuelle (quel que soit le critère)."""
        badge = self.get_object()
        self._check(badge.course)
        student_id = str(request.data.get("student", ""))
        student = (
            badge.course.school_class.students.filter(pk=student_id, is_active=True).first()
            if student_id.isdigit()
            else None
        )
        if student is None:
            raise ValidationError({"student": "Choisissez un élève de la classe."})
        obj = award(badge, student, by=request.user)
        if obj is None:
            raise ValidationError({"student": "Cet élève a déjà ce badge."})
        log_action(request, AuditAction.CREATE, target=obj, details={"action": "attribution manuelle"})
        return Response(AwardSerializer(obj, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def revoke(self, request, pk=None):
        badge = self.get_object()
        self._check(badge.course)
        obj = badge.awards.filter(student_id=request.data.get("student")).first()
        if obj is None:
            raise ValidationError({"student": "Cet élève n'a pas ce badge."})
        withdraw_notifications(badge, obj.student)
        log_action(request, AuditAction.DELETE, target=obj, details={"action": "retrait du badge"})
        obj.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class AwardViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Badges obtenus : les siens (élève), ceux de ses enfants (parent), ceux de ses classes (équipe)."""

    serializer_class = AwardSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        user = self.request.user
        return BadgeAward.objects.filter(
            student__in=visible_students(user), badge__course__in=visible_courses(user)
        ).select_related("badge__course__school_class", "badge__course__teacher__user", "student", "awarded_by")

    @action(detail=True, methods=["get"])
    def certificate(self, request, pk=None):
        obj = self.get_object()
        if not obj.badge.is_certificate:
            raise ValidationError({"detail": "Ce badge ne donne pas de certificat."})
        url = f"{settings.FRONTEND_URL}/verifier/{obj.code}"
        data = AwardSerializer(obj, context={"request": request}).data
        data["verify_url"] = url
        data["qr_svg"] = segno.make(url, error="m").svg_data_uri(scale=3)
        data["school_name"] = settings.SCHOOL_NAME
        log_action(request, AuditAction.DOWNLOAD, target=obj, details={"export": "certificat"})
        return Response(data)


class VerifyThrottle(AnonRateThrottle):
    rate = "30/min"


class VerifyCertificateView(APIView):
    """Vérification publique d'un certificat par son code (QR code imprimé) : informations minimales."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [VerifyThrottle]

    def get(self, request, code):
        obj = (
            BadgeAward.objects.select_related("badge__course__school_class", "student")
            .filter(code=code, badge__is_certificate=True)
            .first()
        )
        if obj is None:
            # Même QR code et même page publique pour les certificats de scolarité.
            from school.certificates import verify_school_certificate

            data = verify_school_certificate(code)
            if data is None:
                raise Http404
            return Response(data)
        student = obj.student
        return Response(
            {
                "valid": True,
                "student": f"{student.first_name} {student.last_name[:1]}.",
                "badge": obj.badge.name,
                "course": obj.badge.course.title,
                "awarded_at": obj.awarded_at.date(),
                "school_name": settings.SCHOOL_NAME,
            }
        )
