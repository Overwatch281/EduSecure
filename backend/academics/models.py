from decimal import Decimal

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models

from school.models import SchoolClass, Student, Teacher


class Subject(models.Model):
    name = models.CharField("nom", max_length=100, unique=True)
    code = models.CharField(max_length=20, unique=True)
    credits = models.PositiveSmallIntegerField("crédits", null=True, blank=True)

    class Meta:
        verbose_name = "matière"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Term(models.IntegerChoices):
    T1 = 1, "1er trimestre"
    T2 = 2, "2e trimestre"
    T3 = 3, "3e trimestre"


class Evaluation(models.Model):
    """Un devoir, une interrogation ou un examen donné à une classe."""

    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, related_name="evaluations", verbose_name="classe"
    )
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="evaluations", verbose_name="matière")
    teacher = models.ForeignKey(
        Teacher, null=True, on_delete=models.SET_NULL, related_name="evaluations", verbose_name="enseignant"
    )
    title = models.CharField("intitulé", max_length=150)
    date = models.DateField()
    term = models.PositiveSmallIntegerField("trimestre", choices=Term.choices)
    coefficient = models.DecimalField(
        max_digits=4, decimal_places=2, default=Decimal("1"), validators=[MinValueValidator(Decimal("0.01"))]
    )
    max_score = models.DecimalField(
        "barème", max_digits=5, decimal_places=2, default=Decimal("20"), validators=[MinValueValidator(Decimal("1"))]
    )

    class Meta:
        verbose_name = "évaluation"
        ordering = ["-date", "title"]

    def __str__(self) -> str:
        return f"{self.title} – {self.subject} ({self.school_class.name})"


class Grade(models.Model):
    evaluation = models.ForeignKey(Evaluation, on_delete=models.CASCADE, related_name="grades")
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="grades", verbose_name="élève")
    score = models.DecimalField(
        "note", max_digits=5, decimal_places=2, null=True, blank=True, validators=[MinValueValidator(Decimal("0"))]
    )
    is_absent = models.BooleanField("absent à l'évaluation", default=False)
    comment = models.CharField("appréciation", max_length=255, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "note"
        ordering = ["evaluation", "student__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["evaluation", "student"], name="une_note_par_eleve_et_evaluation"),
        ]

    def __str__(self) -> str:
        return f"{self.student} : {self.score if self.score is not None else 'abs'}"


class Absence(models.Model):
    class Kind(models.TextChoices):
        ABSENCE = "ABSENCE", "Absence"
        LATE = "LATE", "Retard"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="absences", verbose_name="élève")
    date = models.DateField()
    kind = models.CharField("type", max_length=10, choices=Kind.choices, default=Kind.ABSENCE)
    period = models.CharField("créneau", max_length=50, blank=True, help_text="Par exemple 8h-10h ou matin")
    subject = models.ForeignKey(Subject, null=True, blank=True, on_delete=models.SET_NULL, verbose_name="matière")
    is_justified = models.BooleanField("justifiée", default=False)
    reason = models.CharField("motif", max_length=255, blank=True)
    recorded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+", verbose_name="saisie par"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "absence"
        ordering = ["-date", "student__last_name"]

    def __str__(self) -> str:
        return f"{self.get_kind_display()} {self.student} {self.date}"
