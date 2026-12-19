from rest_framework import serializers

from accounts.models import Role

from .models import Department, Enrollment, Program, SchoolClass, SchoolYear, Student, Teacher


def _check_role(user, role, label):
    if user is not None and user.role != role:
        raise serializers.ValidationError(f"Le compte doit avoir le rôle {label}.")
    return user


class SchoolYearSerializer(serializers.ModelSerializer):
    class Meta:
        model = SchoolYear
        fields = ["id", "label", "start_date", "end_date", "is_current"]

    def validate(self, attrs):
        start = attrs.get("start_date", getattr(self.instance, "start_date", None))
        end = attrs.get("end_date", getattr(self.instance, "end_date", None))
        if start and end and end <= start:
            raise serializers.ValidationError({"end_date": "La fin doit être après le début."})
        return attrs


class DepartmentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Department
        fields = ["id", "name", "code"]


class ProgramSerializer(serializers.ModelSerializer):
    cycle_label = serializers.CharField(source="get_cycle_display", read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True, default=None)
    class_count = serializers.IntegerField(source="classes.count", read_only=True)

    class Meta:
        model = Program
        fields = [
            "id",
            "name",
            "code",
            "cycle",
            "cycle_label",
            "department",
            "department_name",
            "duration_years",
            "responsible",
            "class_count",
        ]


class TeacherSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(source="user.get_full_name", read_only=True)

    class Meta:
        model = Teacher
        fields = ["id", "user", "full_name", "staff_number", "subjects"]

    def validate_user(self, user):
        return _check_role(user, Role.TEACHER, "Enseignant")


class SchoolClassSerializer(serializers.ModelSerializer):
    student_count = serializers.IntegerField(source="students.count", read_only=True)
    school_year_label = serializers.CharField(source="school_year.label", read_only=True)
    program_name = serializers.CharField(source="program.name", read_only=True, default=None)

    class Meta:
        model = SchoolClass
        fields = [
            "id",
            "name",
            "level",
            "school_year",
            "school_year_label",
            "main_teacher",
            "teachers",
            "capacity",
            "program",
            "program_name",
            "student_count",
        ]


class StudentSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="school_class.name", read_only=True, default=None)

    class Meta:
        model = Student
        fields = [
            "id",
            "registration_number",
            "first_name",
            "last_name",
            "birth_date",
            "sex",
            "school_class",
            "class_name",
            "user",
            "parents",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def validate_user(self, user):
        return _check_role(user, Role.STUDENT, "Élève")

    def validate_parents(self, parents):
        for parent in parents:
            _check_role(parent, Role.PARENT, "Parent")
        return parents

    def validate(self, attrs):
        school_class = attrs.get("school_class")
        if school_class and school_class.capacity:
            current = school_class.students.filter(is_active=True)
            if self.instance:
                current = current.exclude(pk=self.instance.pk)
            if current.count() >= school_class.capacity:
                raise serializers.ValidationError({"school_class": "Cette classe est complète."})
        return attrs


class EnrollmentSerializer(serializers.ModelSerializer):
    student_name = serializers.CharField(source="student.__str__", read_only=True)
    class_name = serializers.CharField(source="school_class.name", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = Enrollment
        fields = [
            "id",
            "student",
            "student_name",
            "school_year",
            "school_class",
            "class_name",
            "status",
            "status_label",
            "enrolled_on",
            "notes",
        ]
        read_only_fields = ["enrolled_on"]

    def validate(self, attrs):
        year = attrs.get("school_year", getattr(self.instance, "school_year", None))
        school_class = attrs.get("school_class", getattr(self.instance, "school_class", None))
        status = attrs.get("status", getattr(self.instance, "status", Enrollment.Status.PENDING))
        if school_class.school_year_id != year.id:
            raise serializers.ValidationError({"school_class": "Cette classe n'appartient pas à l'année choisie."})
        if status == Enrollment.Status.VALIDATED and school_class.capacity:
            taken = school_class.enrollments.filter(status=Enrollment.Status.VALIDATED)
            if self.instance:
                taken = taken.exclude(pk=self.instance.pk)
            if taken.count() >= school_class.capacity:
                raise serializers.ValidationError({"school_class": "Cette classe est complète."})
        return attrs
