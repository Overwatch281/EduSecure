import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from accounts.models import Role


class SchoolYear(models.Model):
    label = models.CharField("libellé", max_length=20, unique=True, help_text="Par exemple 2026-2027")
    start_date = models.DateField("début")
    end_date = models.DateField("fin")
    is_current = models.BooleanField("année en cours", default=False)

    class Meta:
        verbose_name = "année scolaire"
        verbose_name_plural = "années scolaires"
        ordering = ["-start_date"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_current"], condition=Q(is_current=True), name="une_seule_annee_en_cours"
            ),
        ]

    def clean(self):
        if self.start_date and self.end_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "La fin doit être après le début."})

    def __str__(self) -> str:
        return self.label


class Department(models.Model):
    """Département ou faculté."""

    name = models.CharField("nom", max_length=150, unique=True)
    code = models.CharField(max_length=20, unique=True)

    class Meta:
        verbose_name = "département"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Program(models.Model):
    """Formation (filière) : rattachée à un département, elle regroupe des classes."""

    class Cycle(models.TextChoices):
        PRIMARY = "PRIMARY", "Primaire"
        MIDDLE = "MIDDLE", "Collège"
        HIGH = "HIGH", "Lycée"
        BACHELOR = "BACHELOR", "Licence"
        MASTER = "MASTER", "Master"
        VOCATIONAL = "VOCATIONAL", "Formation professionnelle"
        OTHER = "OTHER", "Autre"

    name = models.CharField("nom", max_length=150)
    code = models.CharField(max_length=20, unique=True)
    cycle = models.CharField(max_length=20, choices=Cycle.choices, default=Cycle.OTHER)
    department = models.ForeignKey(
        Department, null=True, blank=True, on_delete=models.PROTECT, related_name="programs", verbose_name="département"
    )
    duration_years = models.PositiveSmallIntegerField("durée (années)", null=True, blank=True)
    responsible = models.ForeignKey(
        "Teacher", null=True, blank=True, on_delete=models.SET_NULL, related_name="programs", verbose_name="responsable"
    )

    class Meta:
        verbose_name = "formation"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class Teacher(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="teacher_profile",
        limit_choices_to={"role": Role.TEACHER},
    )
    staff_number = models.CharField("matricule", max_length=30, unique=True)
    subjects = models.CharField("matières", max_length=255, blank=True)

    class Meta:
        verbose_name = "enseignant"
        ordering = ["user__last_name", "user__first_name"]

    def clean(self):
        if self.user_id and self.user.role != Role.TEACHER:
            raise ValidationError({"user": "Le compte doit avoir le rôle Enseignant."})

    def __str__(self) -> str:
        return str(self.user)


class SchoolClass(models.Model):
    name = models.CharField("nom", max_length=50)
    level = models.CharField("niveau", max_length=50)
    school_year = models.ForeignKey(SchoolYear, on_delete=models.PROTECT, related_name="classes")
    main_teacher = models.ForeignKey(
        Teacher,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="main_classes",
        verbose_name="professeur principal",
    )
    teachers = models.ManyToManyField(Teacher, blank=True, related_name="classes", verbose_name="enseignants")
    capacity = models.PositiveIntegerField("effectif maximal", null=True, blank=True)
    program = models.ForeignKey(
        Program, null=True, blank=True, on_delete=models.PROTECT, related_name="classes", verbose_name="formation"
    )

    class Meta:
        verbose_name = "classe"
        ordering = ["school_year", "level", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school_year", "name"], name="classe_unique_par_annee"),
        ]

    def __str__(self) -> str:
        return f"{self.name} ({self.school_year})"


class Student(models.Model):
    class Sex(models.TextChoices):
        FEMALE = "F", "Féminin"
        MALE = "M", "Masculin"

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="student_profile",
        limit_choices_to={"role": Role.STUDENT},
        verbose_name="compte élève",
    )
    registration_number = models.CharField("matricule", max_length=30, unique=True)
    first_name = models.CharField("prénom", max_length=100)
    last_name = models.CharField("nom", max_length=100)
    birth_date = models.DateField("date de naissance")
    sex = models.CharField("sexe", max_length=1, choices=Sex.choices)
    school_class = models.ForeignKey(
        SchoolClass, null=True, blank=True, on_delete=models.SET_NULL, related_name="students", verbose_name="classe"
    )
    parents = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        blank=True,
        related_name="children",
        limit_choices_to={"role": Role.PARENT},
        verbose_name="parents",
    )
    is_active = models.BooleanField("actif", default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "élève"
        ordering = ["last_name", "first_name"]

    def clean(self):
        if self.user_id and self.user.role != Role.STUDENT:
            raise ValidationError({"user": "Le compte doit avoir le rôle Élève."})

    def __str__(self) -> str:
        return f"{self.last_name.upper()} {self.first_name}"


class Enrollment(models.Model):
    """Inscription d'un élève dans une classe pour une année scolaire."""

    class Status(models.TextChoices):
        PENDING = "PENDING", "En attente"
        VALIDATED = "VALIDATED", "Validée"
        CANCELLED = "CANCELLED", "Annulée"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="enrollments", verbose_name="élève")
    school_year = models.ForeignKey(SchoolYear, on_delete=models.PROTECT, related_name="enrollments")
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.PROTECT, related_name="enrollments", verbose_name="classe"
    )
    status = models.CharField("statut", max_length=20, choices=Status.choices, default=Status.PENDING)
    enrolled_on = models.DateField("date d'inscription", auto_now_add=True)
    notes = models.TextField("remarques", blank=True)

    class Meta:
        verbose_name = "inscription"
        ordering = ["-school_year__start_date", "student__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["student", "school_year"], name="une_inscription_par_annee"),
        ]

    def __str__(self) -> str:
        return f"{self.student} – {self.school_class}"


class SchoolCertificate(models.Model):
    """Certificat de scolarité : une attestation par élève et par année, vérifiable par son code (QR code)."""

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="school_certificates")
    school_year = models.ForeignKey(SchoolYear, on_delete=models.PROTECT, related_name="+")
    # Copie au moment de la délivrance : le certificat reste exact même si l'élève change de classe ensuite.
    class_name = models.CharField("classe", max_length=50)
    student_name = models.CharField("élève", max_length=201)
    birth_date = models.DateField("date de naissance")
    code = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    issued_at = models.DateTimeField(auto_now_add=True)
    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    revoked_at = models.DateTimeField("annulé le", null=True, blank=True)

    class Meta:
        verbose_name = "certificat de scolarité"
        verbose_name_plural = "certificats de scolarité"
        ordering = ["-issued_at"]

    def __str__(self) -> str:
        return f"Certificat de scolarité {self.student_name} ({self.school_year})"
