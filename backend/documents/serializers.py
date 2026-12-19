from rest_framework import serializers

from accounts.models import Role
from accounts.permissions import has_role

from .models import Document
from .validation import validate_upload


class DocumentSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True)
    # Par défaut visible par la famille, y compris quand un formulaire multipart omet la case.
    visible_to_family = serializers.BooleanField(default=True)
    student_name = serializers.CharField(source="student.__str__", read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    uploaded_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Document
        fields = [
            "id",
            "student",
            "student_name",
            "title",
            "category",
            "category_label",
            "file",
            "original_name",
            "content_type",
            "size",
            "visible_to_family",
            "uploaded_by_name",
            "created_at",
        ]
        read_only_fields = ["original_name", "content_type", "size", "created_at"]

    def get_uploaded_by_name(self, obj):
        return (obj.uploaded_by.get_full_name() or obj.uploaded_by.username) if obj.uploaded_by else None

    def validate_file(self, uploaded):
        self._mime, self._sha256 = validate_upload(uploaded)
        return uploaded

    def validate(self, attrs):
        user = self.context["request"].user
        if self.instance is not None and "file" in attrs:
            raise serializers.ValidationError(
                {"file": "Le fichier d'un document ne se remplace pas : déposez-en un nouveau."}
            )
        if self.instance is not None and "student" in attrs and attrs["student"] != self.instance.student:
            raise serializers.ValidationError({"student": "Un document ne change pas d'élève."})
        if user.role == Role.PARENT and not user.is_superuser:
            # Une famille ne dépose que des justificatifs, toujours visibles par elle.
            attrs["category"] = Document.Category.JUSTIFICATION
            attrs["visible_to_family"] = True
        return attrs

    def create(self, validated_data):
        uploaded = validated_data["file"]
        validated_data.update(
            original_name=uploaded.name[:255],
            content_type=self._mime,
            size=uploaded.size,
            sha256=self._sha256,
        )
        return super().create(validated_data)


def can_upload_for(user, student) -> bool:
    if has_role(user, Role.ADMIN, Role.DIRECTION):
        return True
    from school.views import visible_students

    if user.role in (Role.TEACHER, Role.PARENT):
        return visible_students(user).filter(pk=student.pk).exists()
    return False
