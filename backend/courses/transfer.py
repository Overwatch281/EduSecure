"""Export et import de cours (archive ZIP : manifest.json + fichiers).

L'archive contient le contenu pédagogique seulement : chapitres, ressources (avec leurs fichiers), devoirs, quiz
(questions et réponses) et badges. Jamais de données d'élèves (rendus, tentatives, notes, badges obtenus).
"""

import io
import json
import zipfile
from datetime import datetime
from pathlib import PurePosixPath

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.core.files.base import ContentFile
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from documents.validation import COURSE_TYPES, validate_upload

from .models import Assignment, Badge, Quiz, Resource, Section

FORMAT = "edusecure-course"
VERSION = 1
MAX_ENTRIES = 500
MAX_MANIFEST = 5 * 1024 * 1024


def _dt(value):
    return value.isoformat() if value else None


def export_course(course) -> bytes:
    buffer = io.BytesIO()
    files = []
    sections = []
    for section in course.sections.order_by("position", "id"):
        resources = []
        for r in section.resources.order_by("position", "id"):
            item = {
                "kind": r.kind,
                "title": r.title,
                "description": r.description,
                "body": r.body,
                "url": r.url,
                "is_visible": r.is_visible,
            }
            if r.kind == Resource.Kind.FILE and r.file:
                arcname = f"files/{len(files) + 1}{PurePosixPath(r.original_name or r.file.name).suffix.lower()}"
                files.append((arcname, r.file))
                item.update(file=arcname, original_name=r.original_name)
            resources.append(item)
        assignments = [
            {
                "title": a.title,
                "instructions": a.instructions,
                "due_at": _dt(a.due_at),
                "allow_late": a.allow_late,
                "max_score": str(a.max_score),
                "is_visible": a.is_visible,
            }
            for a in section.assignments.order_by("position", "id")
        ]
        quizzes = []
        for q in section.quizzes.order_by("position", "id").prefetch_related("questions__choices"):
            quizzes.append(
                {
                    "title": q.title,
                    "description": q.description,
                    "opens_at": _dt(q.opens_at),
                    "closes_at": _dt(q.closes_at),
                    "time_limit_minutes": q.time_limit_minutes,
                    "max_attempts": q.max_attempts,
                    "shuffle_questions": q.shuffle_questions,
                    "show_answers": q.show_answers,
                    "max_score": str(q.max_score),
                    "is_visible": q.is_visible,
                    "questions": [
                        {
                            "kind": qu.kind,
                            "text": qu.text,
                            "points": str(qu.points),
                            "explanation": qu.explanation,
                            "choices": [{"text": c.text, "is_correct": c.is_correct} for c in qu.choices.all()],
                        }
                        for qu in q.questions.order_by("position", "id")
                    ],
                }
            )
        sections.append(
            {
                "title": section.title,
                "summary": section.summary,
                "is_visible": section.is_visible,
                "resources": resources,
                "assignments": assignments,
                "quizzes": quizzes,
            }
        )
    manifest = {
        "format": FORMAT,
        "version": VERSION,
        "exported_at": timezone.now().isoformat(),
        "course": {"title": course.title, "summary": course.summary, "subject": course.subject.name},
        "sections": sections,
        "badges": [
            {
                "name": b.name,
                "description": b.description,
                "icon": b.icon,
                "criterion": b.criterion,
                "threshold": str(b.threshold) if b.threshold is not None else None,
                "is_certificate": b.is_certificate,
            }
            for b in course.badges.all()
        ],
    }
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        for arcname, field in files:
            try:
                with field.open("rb") as fh:
                    archive.writestr(arcname, fh.read())
            except FileNotFoundError:
                continue
    return buffer.getvalue()


# --- Import -----------------------------------------------------------------------------------------------------


def _err(message):
    raise ValidationError({"detail": message})


def _text(data, key, limit, required=False):
    value = data.get(key, "")
    if value is None:
        value = ""
    if not isinstance(value, str):
        _err(f"Archive invalide : « {key} » doit être un texte.")
    value = value.strip()
    if required and not value:
        _err(f"Archive invalide : « {key} » est vide.")
    return value[:limit]


def _date(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        _err("Archive invalide : date mal formée.")
    return parsed if timezone.is_aware(parsed) else timezone.make_aware(parsed)


def _clean(instance):
    try:
        instance.full_clean(exclude=["section", "course", "evaluation", "created_by", "file"])
    except DjangoValidationError as exc:
        first = next(iter(exc.message_dict.values()))[0] if hasattr(exc, "message_dict") else exc.messages[0]
        _err(f"Archive invalide ({instance._meta.verbose_name} « {getattr(instance, 'title', '')} ») : {first}")


def read_archive(uploaded):
    """Ouvre l'archive et renvoie (manifest, zipfile). Contrôle la taille totale et le nombre d'entrées."""
    if uploaded.size > settings.COURSE_IMPORT_MAX_SIZE:
        _err(f"Archive trop volumineuse (maximum {settings.COURSE_IMPORT_MAX_SIZE // (1024 * 1024)} Mo).")
    try:
        archive = zipfile.ZipFile(uploaded)
        infos = archive.infolist()
    except (zipfile.BadZipFile, OSError):
        _err("Ce fichier n'est pas une archive de cours EduSecure (.zip).")
    if len(infos) > MAX_ENTRIES:
        _err("L'archive contient trop de fichiers.")
    # Protection contre les « bombes » de décompression : taille décompressée annoncée plafonnée.
    if sum(i.file_size for i in infos) > settings.COURSE_IMPORT_MAX_SIZE * 4:
        _err("L'archive décompressée est trop volumineuse.")
    try:
        info = archive.getinfo("manifest.json")
    except KeyError:
        _err("Ce fichier n'est pas une archive de cours EduSecure (manifest.json absent).")
    if info.file_size > MAX_MANIFEST:
        _err("Le manifeste de l'archive est trop volumineux.")
    try:
        manifest = json.loads(archive.read(info).decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        _err("Le manifeste de l'archive est illisible.")
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        _err("Ce fichier n'est pas une archive de cours EduSecure.")
    if manifest.get("version") != VERSION:
        _err("Version d'archive non prise en charge.")
    if not isinstance(manifest.get("sections", []), list) or not isinstance(manifest.get("badges", []), list):
        _err("Archive invalide : structure inattendue.")
    return manifest, archive


def _flatten(errors) -> str:
    if isinstance(errors, dict):
        return " ".join(_flatten(v) for v in errors.values())
    if isinstance(errors, list):
        return " ".join(_flatten(v) for v in errors)
    return str(errors)


def attachment(filename: str, extension: str) -> str:
    """En-tête Content-Disposition sûr : nom ASCII de secours et nom UTF-8 (RFC 6266)."""
    import unicodedata
    from urllib.parse import quote

    clean = "".join(ch for ch in filename.replace(" ", "-") if ch.isalnum() or ch in "-_")[:80] or "fichier"
    ascii_name = unicodedata.normalize("NFKD", clean).encode("ascii", "ignore").decode() or "fichier"
    return f"attachment; filename=\"{ascii_name}.{extension}\"; filename*=UTF-8''{quote(clean)}.{extension}"


def _list(data, key):
    value = data.get(key) or []
    if not isinstance(value, list) or not all(isinstance(v, dict) for v in value):
        _err(f"Archive invalide : « {key} » doit être une liste.")
    return value


@transaction.atomic
def import_course(course, uploaded, user) -> dict:
    """Ajoute le contenu de l'archive à la fin du cours. Les devoirs et quiz importés sont masqués aux élèves
    pour que l'enseignant revoie leurs dates avant de les ouvrir. Tout ou rien : une erreur annule l'import."""
    from .serializers import QuestionSerializer

    manifest, archive = read_archive(uploaded)
    names = set(archive.namelist())
    stored = []
    counts = {"sections": 0, "resources": 0, "assignments": 0, "quizzes": 0, "questions": 0, "badges": 0}
    start = (course.sections.order_by("-position").values_list("position", flat=True).first() or 0) + 1
    try:
        for offset, s in enumerate(_list(manifest, "sections")):
            section = Section(
                course=course,
                title=_text(s, "title", 150, required=True),
                summary=_text(s, "summary", 2000),
                position=start + offset,
                is_visible=bool(s.get("is_visible", True)),
            )
            _clean(section)
            section.save()
            counts["sections"] += 1
            for pos, r in enumerate(_list(s, "resources"), start=1):
                kind = r.get("kind")
                if kind not in Resource.Kind.values:
                    _err("Archive invalide : type de ressource inconnu.")
                res = Resource(
                    section=section,
                    kind=kind,
                    title=_text(r, "title", 150, required=True),
                    description=_text(r, "description", 2000),
                    body=_text(r, "body", 50000) if kind == Resource.Kind.PAGE else "",
                    url=_text(r, "url", 500) if kind == Resource.Kind.LINK else "",
                    position=pos,
                    is_visible=bool(r.get("is_visible", True)),
                    created_by=user,
                )
                if kind == Resource.Kind.LINK and not res.url.lower().startswith(("http://", "https://")):
                    _err(f"Lien refusé dans « {res.title} » : seules les adresses http(s) sont acceptées.")
                if kind == Resource.Kind.FILE:
                    arcname = r.get("file")
                    if not isinstance(arcname, str) or not arcname.startswith("files/") or arcname not in names:
                        _err(f"Fichier manquant dans l'archive pour « {res.title} ».")
                    info = archive.getinfo(arcname)
                    if info.file_size > settings.COURSE_FILE_MAX_SIZE:
                        _err(f"Fichier trop volumineux dans l'archive : « {res.title} ».")
                    original = PurePosixPath(_text(r, "original_name", 255) or arcname).name
                    content = ContentFile(archive.read(info), name=original)
                    try:
                        mime, digest = validate_upload(
                            content, COURSE_TYPES, settings.COURSE_FILE_MAX_SIZE, kind="course"
                        )
                    except Exception as exc:
                        detail = exc.detail[0] if hasattr(exc, "detail") and isinstance(exc.detail, list) else exc
                        _err(f"Fichier refusé (« {original} ») : {detail}")
                    res.original_name, res.content_type, res.size, res.sha256 = original, mime, content.size, digest
                    res.file.save(original, content, save=False)
                    stored.append(res.file.name)
                _clean(res)
                res.save()
                counts["resources"] += 1
            for pos, a in enumerate(_list(s, "assignments"), start=1):
                obj = Assignment(
                    section=section,
                    title=_text(a, "title", 150, required=True),
                    instructions=_text(a, "instructions", 20000, required=True),
                    due_at=_date(a.get("due_at")) or timezone.now(),
                    allow_late=bool(a.get("allow_late", True)),
                    max_score=a.get("max_score") or "20",
                    position=pos,
                    is_visible=False,
                    created_by=user,
                )
                _clean(obj)
                obj.save()
                counts["assignments"] += 1
            for pos, q in enumerate(_list(s, "quizzes"), start=1):
                quiz = Quiz(
                    section=section,
                    title=_text(q, "title", 150, required=True),
                    description=_text(q, "description", 5000),
                    opens_at=_date(q.get("opens_at")),
                    closes_at=_date(q.get("closes_at")),
                    time_limit_minutes=q.get("time_limit_minutes") or None,
                    max_attempts=q.get("max_attempts", 1),
                    shuffle_questions=bool(q.get("shuffle_questions", False)),
                    show_answers=bool(q.get("show_answers", True)),
                    max_score=q.get("max_score") or "20",
                    position=pos,
                    is_visible=False,
                    created_by=user,
                )
                _clean(quiz)
                quiz.save()
                counts["quizzes"] += 1
                for question in _list(q, "questions"):
                    data = {
                        "quiz": quiz.pk,
                        "kind": question.get("kind"),
                        "text": question.get("text"),
                        "points": question.get("points", "1"),
                        "explanation": question.get("explanation") or "",
                        "choices": question.get("choices") or [],
                    }
                    if data["kind"] == "TRUE_FALSE":
                        choices = data.pop("choices")
                        true = next((c for c in choices if isinstance(c, dict) and c.get("text") == "Vrai"), None)
                        data["answer"] = bool(true and true.get("is_correct"))
                    serializer = QuestionSerializer(data=data)
                    if not serializer.is_valid():
                        _err(f"Question invalide dans le quiz « {quiz.title} » : {_flatten(serializer.errors)}")
                    serializer.save()
                    counts["questions"] += 1
        for b in _list(manifest, "badges"):
            badge = Badge(
                course=course,
                name=_text(b, "name", 100, required=True),
                description=_text(b, "description", 300),
                icon=b.get("icon") or Badge.Icon.STAR,
                criterion=b.get("criterion") or Badge.Criterion.MANUAL,
                threshold=b.get("threshold"),
                is_certificate=bool(b.get("is_certificate", False)),
            )
            _clean(badge)
            if badge.criterion == Badge.Criterion.AVERAGE and badge.threshold is None:
                _err(f"Badge « {badge.name} » : moyenne minimale manquante.")
            badge.save()
            counts["badges"] += 1
    except Exception:
        # L'annulation de la transaction ne supprime pas les fichiers déjà écrits sur le disque.
        for name in stored:
            Resource.file.field.storage.delete(name)
        raise
    return counts
