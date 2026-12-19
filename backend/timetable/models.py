from django.core.exceptions import ValidationError
from django.db import models

from academics.models import Subject
from school.models import SchoolClass, Teacher


class Weekday(models.IntegerChoices):
    MONDAY = 1, "Lundi"
    TUESDAY = 2, "Mardi"
    WEDNESDAY = 3, "Mercredi"
    THURSDAY = 4, "Jeudi"
    FRIDAY = 5, "Vendredi"
    SATURDAY = 6, "Samedi"


class TimeSlot(models.Model):
    """Un cours hebdomadaire : une classe, une matière, un enseignant, un jour et un horaire."""

    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="slots", verbose_name="classe")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="slots", verbose_name="matière")
    teacher = models.ForeignKey(
        Teacher, null=True, blank=True, on_delete=models.SET_NULL, related_name="slots", verbose_name="enseignant"
    )
    weekday = models.PositiveSmallIntegerField("jour", choices=Weekday.choices)
    start_time = models.TimeField("début")
    end_time = models.TimeField("fin")
    room = models.CharField("salle", max_length=50, blank=True)

    class Meta:
        verbose_name = "créneau"
        ordering = ["weekday", "start_time"]

    def clean(self):
        if self.start_time and self.end_time and self.end_time <= self.start_time:
            raise ValidationError({"end_time": "La fin doit être après le début."})

    def conflicts(self):
        """Créneaux du même jour qui se chevauchent avec la même classe, le même enseignant ou la même salle."""
        overlapping = TimeSlot.objects.filter(
            weekday=self.weekday, start_time__lt=self.end_time, end_time__gt=self.start_time
        )
        if self.pk:
            overlapping = overlapping.exclude(pk=self.pk)
        same = models.Q(school_class_id=self.school_class_id)
        if self.teacher_id:
            same |= models.Q(teacher_id=self.teacher_id)
        if self.room:
            same |= models.Q(room__iexact=self.room)
        return overlapping.filter(same).select_related("school_class", "teacher__user")

    def __str__(self) -> str:
        return (
            f"{self.get_weekday_display()} {self.start_time:%H:%M}-{self.end_time:%H:%M} "
            f"{self.subject} ({self.school_class.name})"
        )
