"""Espaces de cours en ligne : un cours par classe et par matière, découpé en sections (chapitres)
contenant des ressources (fichiers, liens, pages de texte). Les élèves cochent ce qu'ils ont terminé."""

import uuid
from pathlib import Path

from django.conf import settings
from django.db import models

from academics.models import Subject
from school.models import SchoolClass, Student, Teacher


def course_file_path(instance, filename):
    """Nom aléatoire sur le disque : le nom d'origine n'est jamais utilisé."""
    return f"cours/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Course(models.Model):
    school_class = models.ForeignKey(
        SchoolClass, on_delete=models.CASCADE, related_name="courses", verbose_name="classe"
    )
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="courses", verbose_name="matière")
    teacher = models.ForeignKey(
        Teacher, null=True, blank=True, on_delete=models.SET_NULL, related_name="courses", verbose_name="enseignant"
    )
    title = models.CharField("titre", max_length=150)
    summary = models.TextField("présentation", max_length=5000, blank=True)
    is_published = models.BooleanField("visible par les élèves", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "cours"
        verbose_name_plural = "cours"
        ordering = ["school_class__name", "subject__name"]
        constraints = [models.UniqueConstraint(fields=["school_class", "subject"], name="un_cours_par_classe_matiere")]

    def __str__(self) -> str:
        return f"{self.title} ({self.school_class.name})"


class Section(models.Model):
    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="sections", verbose_name="cours")
    title = models.CharField("titre", max_length=150)
    summary = models.TextField("résumé", max_length=2000, blank=True)
    position = models.PositiveIntegerField(default=0)
    is_visible = models.BooleanField("visible par les élèves", default=True)

    class Meta:
        verbose_name = "section"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return self.title


class Resource(models.Model):
    class Kind(models.TextChoices):
        FILE = "FILE", "Fichier"
        LINK = "LINK", "Lien"
        PAGE = "PAGE", "Page de texte"

    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="resources", verbose_name="section")
    kind = models.CharField("type", max_length=10, choices=Kind.choices)
    title = models.CharField("titre", max_length=150)
    description = models.TextField("description", max_length=2000, blank=True)
    body = models.TextField("contenu", max_length=50000, blank=True)
    url = models.URLField("adresse", max_length=500, blank=True)
    file = models.FileField("fichier", upload_to=course_file_path, blank=True)
    original_name = models.CharField("nom d'origine", max_length=255, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField("taille (octets)", default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    position = models.PositiveIntegerField(default=0)
    is_visible = models.BooleanField("visible par les élèves", default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "ressource"
        ordering = ["position", "id"]

    @property
    def course(self):
        return self.section.course

    def __str__(self) -> str:
        return self.title


class Completion(models.Model):
    """Une ressource marquée comme terminée par un élève."""

    resource = models.ForeignKey(Resource, on_delete=models.CASCADE, related_name="completions")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="completions")
    completed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "activité terminée"
        constraints = [models.UniqueConstraint(fields=["resource", "student"], name="une_completion_par_eleve")]
