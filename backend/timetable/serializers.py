from rest_framework import serializers

from .models import TimeSlot


class TimeSlotSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="school_class.name", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    teacher_name = serializers.CharField(source="teacher.user.get_full_name", read_only=True, default=None)
    weekday_label = serializers.CharField(source="get_weekday_display", read_only=True)

    class Meta:
        model = TimeSlot
        fields = [
            "id",
            "school_class",
            "class_name",
            "subject",
            "subject_name",
            "teacher",
            "teacher_name",
            "weekday",
            "weekday_label",
            "start_time",
            "end_time",
            "room",
        ]

    def validate(self, attrs):
        data = {
            field: attrs.get(field, getattr(self.instance, field, None))
            for field in ["school_class", "subject", "teacher", "weekday", "start_time", "end_time", "room"]
        }
        if data["end_time"] <= data["start_time"]:
            raise serializers.ValidationError({"end_time": "La fin doit être après le début."})
        teacher, school_class = data["teacher"], data["school_class"]
        if teacher and not (
            school_class.teachers.filter(pk=teacher.pk).exists() or school_class.main_teacher_id == teacher.pk
        ):
            raise serializers.ValidationError({"teacher": "Cet enseignant n'est pas affecté à cette classe."})

        candidate = TimeSlot(pk=getattr(self.instance, "pk", None), **{**data, "room": data["room"] or ""})
        conflicts = list(candidate.conflicts()[:5])
        if conflicts:
            raise serializers.ValidationError({"non_field_errors": self._describe(candidate, conflicts)})
        return attrs

    @staticmethod
    def _describe(candidate, conflicts):
        """Un message court : chaque cause une seule fois, suivie des horaires concernés."""
        reasons = []
        for other in conflicts:
            if other.school_class_id == candidate.school_class_id:
                reasons.append(f"la classe {other.school_class.name} a déjà cours")
            if candidate.teacher_id and other.teacher_id == candidate.teacher_id:
                reasons.append(f"{other.teacher.user.get_full_name()} enseigne déjà")
            if candidate.room and other.room.lower() == candidate.room.lower():
                reasons.append(f"la salle {other.room} est occupée")
        unique = list(dict.fromkeys(reasons))
        times = ", ".join(f"{o.start_time:%H:%M}-{o.end_time:%H:%M}" for o in conflicts)
        return f"Conflit d'horaire : {', '.join(unique)} ({times})."
