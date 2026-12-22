from decimal import ROUND_HALF_UP, Decimal
from urllib.parse import urlparse

from django.conf import settings
from django.utils import timezone
from rest_framework import serializers

from academics.models import Evaluation
from accounts.models import Role
from documents.validation import COURSE_TYPES, validate_upload

from . import quiz as quiz_rules
from .access import can_edit, sees_hidden, student_of
from .models import Assignment, Attempt, Choice, Completion, Course, Question, Quiz, Resource, Section, Submission


def grades_info(obj):
    """Trimestre et coefficient de l'évaluation liée, ou None si l'activité ne compte pas dans les notes."""
    if obj.evaluation_id is None:
        return None
    return {"term": obj.evaluation.get_term_display(), "coefficient": f"{float(obj.evaluation.coefficient):g}"}


def course_progress(course, student) -> dict:
    """Activités visibles terminées par un élève : ressources cochées et devoirs rendus."""
    visible = Resource.objects.filter(section__course=course, section__is_visible=True, is_visible=True)
    assignments = Assignment.objects.filter(section__course=course, section__is_visible=True, is_visible=True)
    quizzes = Quiz.objects.filter(section__course=course, section__is_visible=True, is_visible=True)
    total = visible.count() + assignments.count() + quizzes.count()
    done = 0
    if student:
        done = Completion.objects.filter(resource__in=visible, student=student).count()
        done += Submission.objects.filter(assignment__in=assignments, student=student).count()
        done += (
            Attempt.objects.filter(quiz__in=quizzes, student=student, submitted_at__isnull=False)
            .values("quiz")
            .distinct()
            .count()
        )
    return {"done": done, "total": total, "percent": round(100 * done / total) if total else 0}


class CourseSerializer(serializers.ModelSerializer):
    class_name = serializers.CharField(source="school_class.name", read_only=True)
    subject_name = serializers.CharField(source="subject.name", read_only=True)
    teacher_name = serializers.SerializerMethodField()
    teacher_user = serializers.SerializerMethodField()
    discussion_count = serializers.SerializerMethodField()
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
            "teacher_user",
            "discussion_count",
            "title",
            "summary",
            "is_published",
            "can_edit",
            "progress",
            "children_progress",
            "updated_at",
        ]

    def get_teacher_user(self, obj):
        return obj.teacher.user_id if obj.teacher_id else None

    def get_discussion_count(self, obj):
        return obj.discussions.count()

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


class SubmissionSerializer(serializers.ModelSerializer):
    file = serializers.FileField(write_only=True, required=False)
    student_name = serializers.SerializerMethodField()
    is_late = serializers.BooleanField(read_only=True)
    has_file = serializers.SerializerMethodField()
    max_score = serializers.DecimalField(source="assignment.max_score", max_digits=5, decimal_places=2, read_only=True)

    class Meta:
        model = Submission
        fields = [
            "id",
            "assignment",
            "student",
            "student_name",
            "text",
            "file",
            "has_file",
            "original_name",
            "size",
            "submitted_at",
            "is_late",
            "score",
            "max_score",
            "feedback",
            "graded_at",
        ]
        read_only_fields = [
            "student",
            "original_name",
            "size",
            "submitted_at",
            "score",
            "feedback",
            "graded_at",
        ]

    def get_student_name(self, obj):
        return f"{obj.student.last_name} {obj.student.first_name}"

    def get_has_file(self, obj):
        return bool(obj.file)

    def validate_file(self, uploaded):
        self._mime, self._sha256 = validate_upload(
            uploaded, allowed=COURSE_TYPES, max_size=settings.COURSE_FILE_MAX_SIZE, kind="course"
        )
        return uploaded

    def validate(self, attrs):
        request = self.context["request"]
        keeps_file = Submission.objects.filter(assignment=attrs.get("assignment"), student__user=request.user).exclude(
            file=""
        ).exists() and str(request.data.get("remove_file", "")).lower() not in ("true", "1", "on")
        if not attrs.get("text", "").strip() and not attrs.get("file") and not keeps_file:
            raise serializers.ValidationError({"text": "Écrivez une réponse ou joignez un fichier."})
        return attrs

    def file_fields(self):
        uploaded = self.validated_data.get("file")
        if not uploaded:
            return {}
        return {
            "original_name": uploaded.name[:255],
            "content_type": self._mime,
            "size": uploaded.size,
            "sha256": self._sha256,
        }


class AssignmentSerializer(serializers.ModelSerializer):
    counts_in_grades = serializers.BooleanField(write_only=True, required=False, default=False)
    term = serializers.IntegerField(write_only=True, required=False, min_value=1, max_value=3)
    coefficient = serializers.DecimalField(
        write_only=True, required=False, max_digits=4, decimal_places=2, min_value=Decimal("0.01")
    )
    in_grades = serializers.SerializerMethodField()
    is_visible = serializers.BooleanField(default=True)
    is_open = serializers.SerializerMethodField()
    course = serializers.IntegerField(source="section.course_id", read_only=True)
    my_submission = serializers.SerializerMethodField()
    stats = serializers.SerializerMethodField()

    class Meta:
        model = Assignment
        fields = [
            "id",
            "section",
            "course",
            "title",
            "instructions",
            "due_at",
            "allow_late",
            "max_score",
            "counts_in_grades",
            "term",
            "coefficient",
            "in_grades",
            "is_visible",
            "is_open",
            "my_submission",
            "stats",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def get_in_grades(self, obj):
        return grades_info(obj)

    def get_is_open(self, obj):
        return obj.allow_late or timezone.now() <= obj.due_at

    def get_my_submission(self, obj):
        student = student_of(self.context["request"].user)
        if student is None:
            return None
        sub = next((s for s in obj.submissions.all() if s.student_id == student.id), None)
        return SubmissionSerializer(sub, context=self.context).data if sub else None

    def get_stats(self, obj):
        if not sees_hidden(self.context["request"].user, obj.section.course):
            return None
        subs = list(obj.submissions.all())
        total = obj.section.course.school_class.students.filter(is_active=True).count()
        return {"submitted": len(subs), "graded": sum(1 for s in subs if s.graded_at), "students": total}

    def validate_max_score(self, value):
        if value < 1:
            raise serializers.ValidationError("Le barème doit être d'au moins 1.")
        if self.instance is not None:
            best = (
                self.instance.submissions.exclude(score=None).order_by("-score").values_list("score", flat=True).first()
            )
            if best is not None and value < best:
                raise serializers.ValidationError("Des copies ont déjà une note supérieure à ce barème.")
        return value

    def validate(self, attrs):
        if (
            self.instance is not None
            and "section" in attrs
            and attrs["section"].course_id != self.instance.section.course_id
        ):
            raise serializers.ValidationError({"section": "Un devoir ne change pas de cours."})
        if attrs.get("counts_in_grades") and not attrs.get("term"):
            raise serializers.ValidationError({"term": "Choisissez le trimestre de la note."})
        return attrs

    def _sync_evaluation(self, assignment, term=None, coefficient=None):
        ev = assignment.evaluation
        if ev is None:
            return
        ev.title = assignment.title[:150]
        ev.date = timezone.localtime(assignment.due_at).date()
        ev.max_score = assignment.max_score
        if term:
            ev.term = term
        if coefficient:
            ev.coefficient = coefficient
        ev.save()

    def create(self, validated_data):
        counts = validated_data.pop("counts_in_grades", False)
        term = validated_data.pop("term", None)
        coefficient = validated_data.pop("coefficient", None) or 1
        section = validated_data["section"]
        last = section.assignments.order_by("-position").values_list("position", flat=True).first()
        validated_data["position"] = (last or 0) + 1
        if counts:
            course = section.course
            validated_data["evaluation"] = Evaluation.objects.create(
                school_class=course.school_class,
                subject=course.subject,
                teacher=course.teacher,
                title=validated_data["title"][:150],
                date=timezone.localtime(validated_data["due_at"]).date(),
                term=term,
                coefficient=coefficient,
                max_score=validated_data.get("max_score", 20),
            )
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop("counts_in_grades", None)
        term = validated_data.pop("term", None)
        coefficient = validated_data.pop("coefficient", None)
        instance = super().update(instance, validated_data)
        self._sync_evaluation(instance, term, coefficient)
        return instance


class SectionSerializer(serializers.ModelSerializer):
    resources = serializers.SerializerMethodField()
    assignments = serializers.SerializerMethodField()
    quizzes = serializers.SerializerMethodField()
    is_visible = serializers.BooleanField(default=True)

    class Meta:
        model = Section
        fields = ["id", "course", "title", "summary", "position", "is_visible", "resources", "assignments", "quizzes"]
        read_only_fields = ["position"]

    def get_resources(self, obj):
        items = obj.resources.all()
        if not self.context.get("show_hidden"):
            items = [r for r in items if r.is_visible]
        return ResourceSerializer(items, many=True, context=self.context).data

    def get_assignments(self, obj):
        items = obj.assignments.all()
        if not self.context.get("show_hidden"):
            items = [a for a in items if a.is_visible]
        return AssignmentSerializer(items, many=True, context=self.context).data

    def get_quizzes(self, obj):
        items = obj.quizzes.all()
        if not self.context.get("show_hidden"):
            items = [q for q in items if q.is_visible]
        return QuizSerializer(items, many=True, context=self.context).data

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
        sections = obj.sections.prefetch_related("resources", "assignments__submissions__student", "quizzes")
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


# ---------- Quiz ----------


class ChoiceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Choice
        fields = ["id", "text", "is_correct"]


class QuestionSerializer(serializers.ModelSerializer):
    """Questions vues par l'équipe pédagogique (avec les bonnes réponses)."""

    choices = ChoiceSerializer(many=True, required=False)
    answer = serializers.BooleanField(write_only=True, required=False, help_text="Vrai ou faux : la bonne réponse")
    kind_label = serializers.CharField(source="get_kind_display", read_only=True)

    class Meta:
        model = Question
        fields = ["id", "quiz", "kind", "kind_label", "text", "points", "explanation", "position", "choices", "answer"]
        read_only_fields = ["position"]

    def validate_points(self, value):
        if value <= 0:
            raise serializers.ValidationError("Une question vaut au moins un point.")
        return value

    def validate(self, attrs):
        if self.instance is not None and "quiz" in attrs and attrs["quiz"] != self.instance.quiz:
            raise serializers.ValidationError({"quiz": "Une question ne change pas de quiz."})
        kind = attrs.get("kind", getattr(self.instance, "kind", None))
        if kind == Question.Kind.TRUE_FALSE:
            if "answer" not in attrs and self.instance is None:
                raise serializers.ValidationError({"answer": "Indiquez si l'affirmation est vraie ou fausse."})
            if "answer" in attrs:
                attrs["choices"] = [
                    {"text": "Vrai", "is_correct": attrs["answer"]},
                    {"text": "Faux", "is_correct": not attrs["answer"]},
                ]
        attrs.pop("answer", None)
        choices = attrs.get("choices")
        if choices is None and self.instance is None:
            raise serializers.ValidationError({"choices": "Ajoutez les propositions."})
        if choices is not None:
            choices = [c for c in choices if c.get("text", "").strip()]
            correct = sum(1 for c in choices if c.get("is_correct"))
            if kind == Question.Kind.SHORT:
                if not choices:
                    raise serializers.ValidationError({"choices": "Indiquez au moins une réponse acceptée."})
                for c in choices:
                    c["is_correct"] = True
            elif len(choices) < 2:
                raise serializers.ValidationError({"choices": "Il faut au moins deux propositions."})
            elif kind in (Question.Kind.SINGLE, Question.Kind.TRUE_FALSE) and correct != 1:
                raise serializers.ValidationError({"choices": "Cochez exactement une bonne réponse."})
            elif kind == Question.Kind.MULTIPLE and correct < 1:
                raise serializers.ValidationError({"choices": "Cochez au moins une bonne réponse."})
            attrs["choices"] = choices
        return attrs

    def _save_choices(self, question, choices):
        question.choices.all().delete()
        Choice.objects.bulk_create(
            [
                Choice(
                    question=question, text=c["text"].strip()[:500], is_correct=bool(c.get("is_correct")), position=i
                )
                for i, c in enumerate(choices, start=1)
            ]
        )

    def create(self, validated_data):
        choices = validated_data.pop("choices")
        quiz = validated_data["quiz"]
        last = quiz.questions.order_by("-position").values_list("position", flat=True).first()
        validated_data["position"] = (last or 0) + 1
        question = super().create(validated_data)
        self._save_choices(question, choices)
        return question

    def update(self, instance, validated_data):
        choices = validated_data.pop("choices", None)
        question = super().update(instance, validated_data)
        if choices is not None:
            self._save_choices(question, choices)
        return question


class QuizSerializer(serializers.ModelSerializer):
    counts_in_grades = serializers.BooleanField(write_only=True, required=False, default=False)
    term = serializers.IntegerField(write_only=True, required=False, min_value=1, max_value=3)
    coefficient = serializers.DecimalField(
        write_only=True, required=False, max_digits=4, decimal_places=2, min_value=Decimal("0.01")
    )
    is_visible = serializers.BooleanField(default=True)
    course = serializers.IntegerField(source="section.course_id", read_only=True)
    in_grades = serializers.SerializerMethodField()
    is_open = serializers.SerializerMethodField()
    question_count = serializers.SerializerMethodField()
    my_state = serializers.SerializerMethodField()
    stats = serializers.SerializerMethodField()

    class Meta:
        model = Quiz
        fields = [
            "id",
            "section",
            "course",
            "title",
            "description",
            "opens_at",
            "closes_at",
            "time_limit_minutes",
            "max_attempts",
            "shuffle_questions",
            "show_answers",
            "max_score",
            "counts_in_grades",
            "term",
            "coefficient",
            "in_grades",
            "is_visible",
            "is_open",
            "question_count",
            "my_state",
            "stats",
        ]

    def get_in_grades(self, obj):
        return grades_info(obj)

    def get_is_open(self, obj):
        return quiz_rules.is_open(obj)

    def get_question_count(self, obj):
        return obj.questions.count()

    def get_my_state(self, obj):
        student = student_of(self.context["request"].user)
        if student is None:
            return None
        attempts = list(obj.attempts.filter(student=student))
        done = [a for a in attempts if a.submitted_at]
        current = next((a for a in attempts if not a.submitted_at and not quiz_rules.is_expired(a)), None)
        best = max((a.score for a in done if a.score is not None), default=None)
        return {
            "attempts_used": len(attempts),
            "attempts_left": quiz_rules.attempts_left(obj, student),
            "best_score": best,
            "in_progress": current.id if current else None,
            "last_attempt": done[0].id if done else None,
        }

    def get_stats(self, obj):
        if not sees_hidden(self.context["request"].user, obj.section.course):
            return None
        done = obj.attempts.filter(submitted_at__isnull=False)
        students = done.values("student").distinct().count()
        return {"students_done": students, "attempts": done.count()}

    def validate(self, attrs):
        if (
            self.instance is not None
            and "section" in attrs
            and attrs["section"].course_id != self.instance.section.course_id
        ):
            raise serializers.ValidationError({"section": "Un quiz ne change pas de cours."})
        if attrs.get("counts_in_grades") and not attrs.get("term"):
            raise serializers.ValidationError({"term": "Choisissez le trimestre de la note."})
        opens = attrs.get("opens_at", getattr(self.instance, "opens_at", None))
        closes = attrs.get("closes_at", getattr(self.instance, "closes_at", None))
        if opens and closes and closes <= opens:
            raise serializers.ValidationError({"closes_at": "La fermeture doit être après l'ouverture."})
        if "max_score" in attrs and attrs["max_score"] < 1:
            raise serializers.ValidationError({"max_score": "La note doit être sur au moins 1."})
        return attrs

    def create(self, validated_data):
        counts = validated_data.pop("counts_in_grades", False)
        term = validated_data.pop("term", None)
        coefficient = validated_data.pop("coefficient", None) or 1
        section = validated_data["section"]
        last = section.quizzes.order_by("-position").values_list("position", flat=True).first()
        validated_data["position"] = (last or 0) + 1
        if counts:
            course = section.course
            when = validated_data.get("closes_at") or validated_data.get("opens_at") or timezone.now()
            validated_data["evaluation"] = Evaluation.objects.create(
                school_class=course.school_class,
                subject=course.subject,
                teacher=course.teacher,
                title=validated_data["title"][:150],
                date=timezone.localtime(when).date(),
                term=term,
                coefficient=coefficient,
                max_score=validated_data.get("max_score", 20),
            )
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop("counts_in_grades", None)
        term = validated_data.pop("term", None)
        coefficient = validated_data.pop("coefficient", None)
        instance = super().update(instance, validated_data)
        ev = instance.evaluation
        if ev is not None:
            ev.title = instance.title[:150]
            ev.max_score = instance.max_score
            if term:
                ev.term = term
            if coefficient:
                ev.coefficient = coefficient
            ev.save()
        return instance


class AttemptSerializer(serializers.ModelSerializer):
    """Tentative vue par l'élève : jamais les bonnes réponses avant la fin, puis selon le réglage du quiz."""

    quiz_title = serializers.CharField(source="quiz.title", read_only=True)
    course = serializers.IntegerField(source="quiz.section.course_id", read_only=True)
    max_score = serializers.DecimalField(source="quiz.max_score", max_digits=5, decimal_places=2, read_only=True)
    student_name = serializers.SerializerMethodField()
    questions = serializers.SerializerMethodField()

    class Meta:
        model = Attempt
        fields = [
            "id",
            "quiz",
            "quiz_title",
            "course",
            "student_name",
            "started_at",
            "deadline",
            "submitted_at",
            "expired",
            "points",
            "max_points",
            "score",
            "max_score",
            "answers",
            "questions",
        ]

    def get_student_name(self, obj):
        return f"{obj.student.last_name} {obj.student.first_name}"

    def get_questions(self, obj):
        by_id = {q.id: q for q in obj.quiz.questions.prefetch_related("choices")}
        user = self.context["request"].user
        reveal = obj.submitted_at is not None and (obj.quiz.show_answers or sees_hidden(user, obj.quiz.section.course))
        items = []
        for number, qid in enumerate(obj.question_order, start=1):
            q = by_id.get(qid)
            if q is None:
                continue
            item = {
                "id": q.id,
                "number": number,
                "kind": q.kind,
                "text": q.text,
                "points": q.points,
                "choices": []
                if q.kind == Question.Kind.SHORT
                else [{"id": c.id, "text": c.text} for c in q.choices.all()],
            }
            if reveal:
                item["correct"] = [
                    c.text if q.kind == Question.Kind.SHORT else c.id for c in q.choices.all() if c.is_correct
                ]
                item["earned"] = quiz_rules.question_points(q, obj.answers.get(str(q.id))).quantize(
                    Decimal("0.01"), ROUND_HALF_UP
                )
                item["explanation"] = q.explanation
            items.append(item)
        return items
