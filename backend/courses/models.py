"""Espaces de cours en ligne : un cours par classe et par matière, découpé en sections (chapitres)
contenant des ressources (fichiers, liens, pages de texte). Les élèves cochent ce qu'ils ont terminé."""

import uuid
from pathlib import Path

from django.conf import settings
from django.db import models
from django.utils import timezone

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


def submission_file_path(instance, filename):
    return f"devoirs/{uuid.uuid4().hex}{Path(filename).suffix.lower()}"


class Assignment(models.Model):
    """Devoir à rendre en ligne : consigne, date limite, dépôt par l'élève, correction par l'enseignant.

    S'il compte dans les notes, une évaluation est créée dans le carnet de notes et chaque correction y est reportée.
    """

    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="assignments", verbose_name="section")
    title = models.CharField("titre", max_length=150)
    instructions = models.TextField("consigne", max_length=20000)
    due_at = models.DateTimeField("date limite")
    allow_late = models.BooleanField("accepter les rendus en retard", default=True)
    max_score = models.DecimalField("barème", max_digits=5, decimal_places=2, default=20)
    evaluation = models.OneToOneField(
        "academics.Evaluation",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="assignment",
        verbose_name="évaluation liée",
    )
    position = models.PositiveIntegerField(default=0)
    is_visible = models.BooleanField("visible par les élèves", default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "devoir"
        ordering = ["due_at", "id"]

    @property
    def course(self):
        return self.section.course

    def __str__(self) -> str:
        return self.title


class Submission(models.Model):
    """Travail rendu par un élève pour un devoir (un seul rendu par élève, modifiable avant correction)."""

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="submissions", verbose_name="élève")
    text = models.TextField("réponse", max_length=20000, blank=True)
    file = models.FileField("fichier", upload_to=submission_file_path, blank=True)
    original_name = models.CharField("nom d'origine", max_length=255, blank=True)
    content_type = models.CharField(max_length=100, blank=True)
    size = models.PositiveIntegerField("taille (octets)", default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    submitted_at = models.DateTimeField("rendu le")
    score = models.DecimalField("note", max_digits=5, decimal_places=2, null=True, blank=True)
    feedback = models.TextField("commentaire", max_length=5000, blank=True)
    graded_at = models.DateTimeField("corrigé le", null=True, blank=True)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "rendu"
        ordering = ["assignment", "student__last_name"]
        constraints = [models.UniqueConstraint(fields=["assignment", "student"], name="un_rendu_par_eleve")]

    @property
    def is_late(self) -> bool:
        return self.submitted_at > self.assignment.due_at

    def __str__(self) -> str:
        return f"{self.assignment} – {self.student}"


class Quiz(models.Model):
    """Test en ligne corrigé automatiquement (QCM, vrai/faux, réponse courte)."""

    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="quizzes", verbose_name="section")
    title = models.CharField("titre", max_length=150)
    description = models.TextField("consignes", max_length=5000, blank=True)
    opens_at = models.DateTimeField("ouverture", null=True, blank=True)
    closes_at = models.DateTimeField("fermeture", null=True, blank=True)
    time_limit_minutes = models.PositiveSmallIntegerField("durée (minutes)", null=True, blank=True)
    max_attempts = models.PositiveSmallIntegerField("tentatives autorisées", default=1, help_text="0 = illimité")
    shuffle_questions = models.BooleanField("mélanger les questions", default=False)
    show_answers = models.BooleanField("montrer la correction après la tentative", default=True)
    max_score = models.DecimalField("note sur", max_digits=5, decimal_places=2, default=20)
    evaluation = models.OneToOneField(
        "academics.Evaluation", null=True, blank=True, on_delete=models.SET_NULL, related_name="quiz"
    )
    position = models.PositiveIntegerField(default=0)
    is_visible = models.BooleanField("visible par les élèves", default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "quiz"
        verbose_name_plural = "quiz"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return self.title


class Question(models.Model):
    class Kind(models.TextChoices):
        SINGLE = "SINGLE", "Choix unique"
        MULTIPLE = "MULTIPLE", "Choix multiples"
        TRUE_FALSE = "TRUE_FALSE", "Vrai ou faux"
        SHORT = "SHORT", "Réponse courte"

    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="questions")
    kind = models.CharField("type", max_length=12, choices=Kind.choices)
    text = models.TextField("énoncé", max_length=5000)
    points = models.DecimalField(max_digits=5, decimal_places=2, default=1)
    explanation = models.TextField("explication (après correction)", max_length=5000, blank=True)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "question"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return self.text[:60]


class Choice(models.Model):
    """Proposition d'une question à choix, ou réponse acceptée d'une question à réponse courte."""

    question = models.ForeignKey(Question, on_delete=models.CASCADE, related_name="choices")
    text = models.CharField("texte", max_length=500)
    is_correct = models.BooleanField("bonne réponse", default=False)
    position = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "proposition"
        ordering = ["position", "id"]


class Attempt(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="attempts")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="quiz_attempts")
    started_at = models.DateTimeField("commencée le")
    deadline = models.DateTimeField("à rendre avant", null=True, blank=True)
    submitted_at = models.DateTimeField("terminée le", null=True, blank=True)
    question_order = models.JSONField(default=list)
    answers = models.JSONField(default=dict)
    points = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    max_points = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    score = models.DecimalField("note", max_digits=5, decimal_places=2, null=True, blank=True)
    expired = models.BooleanField("temps dépassé", default=False)

    class Meta:
        verbose_name = "tentative"
        ordering = ["-started_at"]

    def __str__(self) -> str:
        return f"{self.quiz} – {self.student}"


class Discussion(models.Model):
    """Sujet du forum d'un cours."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="discussions", verbose_name="cours")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+", verbose_name="auteur"
    )
    title = models.CharField("sujet", max_length=150)
    is_pinned = models.BooleanField("épinglé", default=False)
    is_locked = models.BooleanField("fermé", default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_post_at = models.DateTimeField("dernier message", default=timezone.now)

    class Meta:
        verbose_name = "discussion"
        ordering = ["-is_pinned", "-last_post_at"]

    def __str__(self) -> str:
        return self.title


class Post(models.Model):
    discussion = models.ForeignKey(Discussion, on_delete=models.CASCADE, related_name="posts")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+", verbose_name="auteur"
    )
    body = models.TextField("message", max_length=10000)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField("modifié le", null=True, blank=True)

    class Meta:
        verbose_name = "message du forum"
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return f"{self.discussion} – {timezone.localtime(self.created_at):%d/%m/%Y %H:%M}"


class Badge(models.Model):
    """Récompense d'un cours, attribuée automatiquement (cours terminé, moyenne atteinte) ou à la main."""

    class Criterion(models.TextChoices):
        COMPLETION = "COMPLETION", "Cours terminé (100 %)"
        AVERAGE = "AVERAGE", "Moyenne du cours atteinte"
        MANUAL = "MANUAL", "Attribué par l'enseignant"

    class Icon(models.TextChoices):
        STAR = "star", "Étoile"
        MEDAL = "medal", "Médaille"
        TROPHY = "trophy", "Trophée"
        ROCKET = "rocket", "Fusée"
        BOOK = "book", "Livre"
        LIGHTBULB = "lightbulb", "Ampoule"

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="badges", verbose_name="cours")
    name = models.CharField("nom", max_length=100)
    description = models.CharField("description", max_length=300, blank=True)
    icon = models.CharField("icône", max_length=20, choices=Icon.choices, default=Icon.STAR)
    criterion = models.CharField("critère", max_length=20, choices=Criterion.choices, default=Criterion.COMPLETION)
    threshold = models.DecimalField("moyenne minimale /20", max_digits=4, decimal_places=2, null=True, blank=True)
    is_certificate = models.BooleanField("donne un certificat", default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "badge"
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return self.name


class BadgeAward(models.Model):
    badge = models.ForeignKey(Badge, on_delete=models.CASCADE, related_name="awards")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="badges", verbose_name="élève")
    awarded_at = models.DateTimeField("obtenu le", auto_now_add=True)
    awarded_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    code = models.UUIDField("code de vérification", default=uuid.uuid4, unique=True, editable=False)

    class Meta:
        verbose_name = "badge obtenu"
        ordering = ["-awarded_at"]
        constraints = [models.UniqueConstraint(fields=["badge", "student"], name="unique_badge_award")]

    def __str__(self) -> str:
        return f"{self.badge} – {self.student}"


class VirtualSession(models.Model):
    """Classe virtuelle : lien vers une visioconférence (Jitsi, BigBlueButton, Teams, Zoom, Meet…)."""

    course = models.ForeignKey(Course, on_delete=models.CASCADE, related_name="virtual_sessions", verbose_name="cours")
    title = models.CharField("titre", max_length=150)
    description = models.TextField("description", max_length=2000, blank=True)
    starts_at = models.DateTimeField("début")
    duration_minutes = models.PositiveSmallIntegerField("durée (minutes)", default=60)
    url = models.URLField("lien de la visioconférence", max_length=500)
    recording_url = models.URLField("lien de l'enregistrement", max_length=500, blank=True)
    is_visible = models.BooleanField("visible par les élèves", default=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "classe virtuelle"
        verbose_name_plural = "classes virtuelles"
        ordering = ["starts_at", "id"]

    def __str__(self) -> str:
        return self.title


class SessionJoin(models.Model):
    """Présence : un participant a ouvert le lien de la classe virtuelle."""

    session = models.ForeignKey(VirtualSession, on_delete=models.CASCADE, related_name="joins")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    first_joined_at = models.DateTimeField(auto_now_add=True)
    last_joined_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "connexion à une classe virtuelle"
        constraints = [models.UniqueConstraint(fields=["session", "user"], name="unique_session_join")]
