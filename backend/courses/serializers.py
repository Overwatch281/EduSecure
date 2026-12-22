from urllib.parse import urlparse

from django.conf import settings
from rest_framework import serializers

from accounts.models import Role
from documents.validation import COURSE_TYPES, validate_upload

from .access import can_edit, sees_hidden, student_of
from .models import Completion, Course, Resource, Section


def course_progress(course, student) -> dict:
    """Ressources visibles terminées par un élève dans un cours."""
    visible = Resource.objects.filter(section__course=course, section__is_visible=True, is_visible=True)
    total = visible.count()
    done = Completion.objects.filter(resource__in=visible, student=student).count() if student else 0
    return {"done": done, "total": total, "percent": round(100 * done / total) if total else 0}


class CourseSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="school_class.name", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    teacher_name = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    progress = serializers.SerializerMethodField()
    children_progress = serializers.SerializerMethodField()

    class Meta:
        model = Course
        fields = [
            "id",
            "school_class",
            "class_name",
            "subject",
            "subject_name",
            "teacher",
            "teacher_name",
            "title",
            "summary",
            "is_published",
            "can_edit",
            "progress",
            "children_progress",
            "updated_at",
        ]

    def get_teacher_name(self, obj):
        return obj.teacher.user.get_full_name() if obj.teacher_id else None

    def get_can_edit(self, obj):
        return can_edit(self.context["request"].user, obj)

    def get_progress(self, obj):
        student = student_of(self.context["request"].user)
        return course_progress(obj, student) if student else None

    def get_children_progress(self, obj):
        """Pour un parent : la progression de chacun de ses enfants dans ce cours."""
        user = self.context["request"].user
        if user.role != Role.PARENT:
            return None
        children = obj.school_class.students.filter(parents=user, is_active=True).order_by("first_name")
        return [{"name": child.first_name, **course_progress(obj, child)} for child in children]

    def validate(self, attrs):
        if self.instance is not None:
            for field in ("school_class", "subject"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError({field: "Ne peut pas être changé après la création du cours."})
        teacher = attrs.get("teacher", getattr(self.instance, "teacher", None))
        school_class = attrs.get("school_class", getattr(self.instance, "school_class", None))
        if teacher and not (
            school_class.teachers.filter(pk=teacher.pk).exists() or school_class.main_teacher_id == teacher.pk
        ):
            raise serializers.ValidationError({"teacher": "Cet enseignant n'est pas affecté à cette classe."})
        return attrs


class ResourceSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True, required=False)
    is_visible = serializers.BooleanField(default=True)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)
    completed = serializers.SerializerMethodField()

    class Meta:
        model = Resource
        fields = [
            "id",
            "section",
            "kind",
            "kind_label",
            "title",
            "description",
            "body",
            "url",
            "file",
            "original_name",
            "content_type",
            "size",
            "position",
            "is_visible",
            "completed",
            "created_at",
        ]
        read_only_fields = ["original_name", "content_type", "size", "position", "created_at"]

    def get_completed(self, obj):
        done = self.context.get("completed_ids")
        return obj.id in done if done is not None else None

    def validate_url(self, value):
        if value and urlparse(value).scheme not in ("http", "https"):
            raise serializers.ValidationError("Seuls les liens http et https sont acceptés.")
        return value

    def validate_file(self, uploaded):
        self._mime, self._sha256 = validate_upload(
            uploaded, allowed=COURSE_TYPES, max_size=settings.COURSE_FILE_MAX_SIZE, kind="course"
        )
        return uploaded

    def validate(self, attrs):
        if self.instance is not None:
            if "file" in attrs:
                raise serializers.ValidationError(
                    {"file": "Le fichier ne se remplace pas : ajoutez une nouvelle ressource."}
                )
            for field in ("kind", "section"):
                if field in attrs and attrs[field] != getattr(self.instance, field):
                    raise serializers.ValidationError({field: "Ne peut pas être changé."})
            return attrs
        kind = attrs.get("kind")
        if kind == Resource.Kind.FILE and not attrs.get("file"):
            raise serializers.ValidationError({"file": "Choisissez un fichier."})
        if kind == Resource.Kind.LINK and not attrs.get("url"):
            raise serializers.ValidationError({"url": "Indiquez l'adresse du lien."})
        if kind == Resource.Kind.PAGE and not attrs.get("body", "").strip():
            raise serializers.ValidationError({"body": "La page est vide."})
        # Seuls les champs du type choisi sont conservés.
        if kind != Resource.Kind.FILE:
            attrs.pop("file", None)
        if kind != Resource.Kind.LINK:
            attrs["url"] = ""
        if kind != Resource.Kind.PAGE:
            attrs["body"] = ""
        return attrs

    def create(self, validated_data):
        uploaded = validated_data.get("file")
        if uploaded:
            validated_data.update(
                original_name=uploaded.name[:255], content_type=self._mime, size=uploaded.size, sha256=self._sha256
            )
        section = validated_data["section"]
        last = section.resources.order_by("-position").values_list("position", flat=True).first()
        validated_data["position"] = (last or 0) + 1
        return super().create(validated_data)


class SectionSerializer(serializers.ModelSerializer):
    resources = serializers.SerializerMethodField()
    is_visible = serializers.BooleanField(default=True)

    class Meta:
        model = Section
        fields = ["id", "course", "title", "summary", "position", "is_visible", "resources"]
        read_only_fields = ["position"]

    def get_resources(self, obj):
        items = obj.resources.all()
        if not self.context.get("show_hidden"):
            items = [r for r in items if r.is_visible]
        return ResourceSerializer(items, many=True, context=self.context).data

    def validate(self, attrs):
        if self.instance is not None and "course" in attrs and attrs["course"] != self.instance.course:
            raise serializers.ValidationError({"course": "Une section ne change pas de cours."})
        return attrs

    def create(self, validated_data):
        course = validated_data["course"]
        last = course.sections.order_by("-position").values_list("position", flat=True).first()
        validated_data["position"] = (last or 0) + 1
        return super().create(validated_data)


class CourseDetailSerializer(CourseSerializer):
    sections = serializers.SerializerMethodField()

    class Meta(CourseSerializer.Meta):
        fields = CourseSerializer.Meta.fields + ["sections"]

    def get_sections(self, obj):
        user = self.context["request"].user
        show_hidden = sees_hidden(user, obj)
        sections = obj.sections.prefetch_related("resources")
        if not show_hidden:
            sections = sections.filter(is_visible=True)
        student = student_of(user)
        completed = (
            set(
                Completion.objects.filter(student=student, resource__section__course=obj).values_list(
                    "resource_id", flat=True
                )
            )
            if student
            else None
        )
        context = {**self.context, "show_hidden": show_hidden, "completed_ids": completed}
        return SectionSerializer(sections, many=True, context=context).data
