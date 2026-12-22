from rest_framework import serializers

from accounts.models import Role
from accounts.permissions import has_role
from school.views import visible_classes

from .models import Absence, Evaluation, Grade, Subject


def teaches(user, school_class) -> bool:
    """Vrai pour la direction, ou pour un enseignant de cette classe."""
    if has_role(user, Role.ADMIN, Role.DIRECTION):
        return True
    return user.role == Role.TEACHER and visible_classes(user).filter(pk=school_class.pk).exists()


class SubjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Subject
        fields = ["id", "name", "code", "credits"]


class EvaluationSerializer(serializers.ModelSerializer):
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    class_name = serializers.CharField(source="school_class.name", read_only=True)
    term_label = serializers.CharField(source="get_term_display", read_only=True)

    class Meta:
        model = Evaluation
        fields = [
            "id",
            "school_class",
            "class_name",
            "subject",
            "subject_name",
            "teacher",
            "title",
            "date",
            "term",
            "term_label",
            "coefficient",
            "max_score",
        ]
        read_only_fields = ["teacher"]

    def validate_school_class(self, school_class):
        if not teaches(self.context["request"].user, school_class):
            raise serializers.ValidationError("Vous n'enseignez pas dans cette classe.")
        return school_class


class GradeSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.__str__", read_only=True)
    evaluation_title = serializers.CharField(source="evaluation.title", read_only=True)
    subject_name = serializers.CharField(source="evaluation.subject.name", read_only=True)
    max_score = serializers.DecimalField(source="evaluation.max_score", max_digits=5, decimal_places=2, read_only=True)
    date = serializers.DateField(source="evaluation.date", read_only=True)

    class Meta:
        model = Grade
        fields = [
            "id",
            "evaluation",
            "evaluation_title",
            "subject_name",
            "date",
            "student",
            "student_name",
            "score",
            "max_score",
            "is_absent",
            "comment",
            "updated_at",
        ]
        read_only_fields = ["updated_at"]

    def validate(self, attrs):
        evaluation = attrs.get("evaluation", getattr(self.instance, "evaluation", None))
        student = attrs.get("student", getattr(self.instance, "student", None))
        score = attrs.get("score", getattr(self.instance, "score", None))
        is_absent = attrs.get("is_absent", getattr(self.instance, "is_absent", False))

        if not teaches(self.context["request"].user, evaluation.school_class):
            raise serializers.ValidationError({"evaluation": "Vous n'enseignez pas dans cette classe."})
        if student.school_class_id != evaluation.school_class_id:
            raise serializers.ValidationError({"student": "Cet élève n'est pas dans la classe de l'évaluation."})
        if score is None and not is_absent:
            raise serializers.ValidationError({"score": "Indiquez une note ou cochez « absent »."})
        if score is not None and is_absent:
            raise serializers.ValidationError({"score": "Un élève absent ne peut pas avoir de note."})
        if score is not None and score > evaluation.max_score:
            raise serializers.ValidationError({"score": f"La note dépasse le barème ({evaluation.max_score})."})
        return attrs


class AbsenceSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.__str__", read_only=True)
    class_name = serializers.CharField(source="student.school_class.name", read_only=True, default=None)
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = Absence
        fields = [
            "id",
            "student",
            "student_name",
            "class_name",
            "date",
            "kind",
            "kind_label",
            "period",
            "subject",
            "is_justified",
            "reason",
            "recorded_by",
            "created_at",
        ]
        read_only_fields = ["recorded_by", "created_at"]

    def validate(self, attrs):
        user = self.context["request"].user
        student = attrs.get("student", getattr(self.instance, "student", None))
        if not has_role(user, Role.ADMIN, Role.DIRECTION):
            if student.school_class is None or not teaches(user, student.school_class):
                raise serializers.ValidationError({"student": "Cet élève n'est pas dans une de vos classes."})
            # La justification d'une absence relève de la vie scolaire, pas de l'enseignant.
            if "is_justified" in attrs and attrs["is_justified"] != getattr(self.instance, "is_justified", False):
                raise serializers.ValidationError({"is_justified": "Seule la direction peut justifier une absence."})
        return attrs
