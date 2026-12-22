"""Contrôle des fichiers déposés : taille, type réel (signature) et extension."""

import hashlib
import zipfile

from django.conf import settings
from rest_framework import serializers

# Type MIME -> (extensions acceptées, signatures de début de fichier)
ALLOWED_TYPES = {
    "application/pdf": ({".pdf"}, [b"%PDF-"]),
    "image/jpeg": ({".jpg", ".jpeg"}, [b"\xff\xd8\xff"]),
    "image/png": ({".png"}, [b"\x89PNG\r\n\x1a\n"]),
}


ZIP = b"PK\x03\x04"

# Supports de cours : en plus des PDF et images, documents bureautiques, audio et vidéo.
# Les formats bureautiques sont des archives ZIP : le type est déduit de l'extension puis vérifié
# dans l'archive (OOXML : [Content_Types].xml ; OpenDocument : fichier « mimetype »).
COURSE_TYPES = {
    **ALLOWED_TYPES,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": ({".docx"}, [ZIP]),
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": ({".xlsx"}, [ZIP]),
    "application/vnd.openxmlformats-officedocument.presentationml.presentation": ({".pptx"}, [ZIP]),
    "application/vnd.oasis.opendocument.text": ({".odt"}, [ZIP]),
    "application/vnd.oasis.opendocument.spreadsheet": ({".ods"}, [ZIP]),
    "application/vnd.oasis.opendocument.presentation": ({".odp"}, [ZIP]),
    "video/mp4": ({".mp4"}, []),
    "audio/mpeg": ({".mp3"}, [b"ID3", b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"]),
}
TYPE_NAMES = {
    "documents": "PDF, JPEG et PNG",
    "course": "PDF, images, Word, Excel, PowerPoint, OpenDocument, MP3 et MP4",
}


def _matches(mime: str, head: bytes, signatures) -> bool:
    if mime == "video/mp4":
        return head[4:8] == b"ftyp"
    return any(head.startswith(sig) for sig in signatures)


def detect_type(head: bytes, name: str = "", allowed=None) -> str | None:
    allowed = allowed or ALLOWED_TYPES
    candidates = [mime for mime, (_ext, sigs) in allowed.items() if _matches(mime, head, sigs)]
    # Plusieurs formats partagent la signature ZIP : on départage par l'extension.
    for mime in candidates:
        if any(name.endswith(ext) for ext in allowed[mime][0]):
            return mime
    return candidates[0] if candidates else None


def _valid_office_archive(uploaded, mime: str) -> bool:
    uploaded.seek(0)
    try:
        with zipfile.ZipFile(uploaded) as archive:
            names = set(archive.namelist())
            if "opendocument" in mime:
                return "mimetype" in names and archive.read("mimetype").decode(errors="ignore") == mime
            return "[Content_Types].xml" in names
    except (zipfile.BadZipFile, KeyError, OSError):
        return False
    finally:
        uploaded.seek(0)


def validate_upload(uploaded, allowed=None, max_size=None, kind="documents"):
    """Renvoie (type MIME, empreinte SHA-256) ou lève une erreur de validation."""
    allowed = allowed or ALLOWED_TYPES
    max_size = max_size or settings.DOCUMENT_MAX_SIZE
    if uploaded.size > max_size:
        raise serializers.ValidationError(f"Fichier trop volumineux (maximum {max_size // (1024 * 1024)} Mo).")
    if uploaded.size == 0:
        raise serializers.ValidationError("Le fichier est vide.")

    name = uploaded.name.lower()
    uploaded.seek(0)
    mime = detect_type(uploaded.read(16), name, allowed)
    if mime is None:
        extension = name.rsplit(".", 1)[-1] if "." in name else ""
        if any(f".{extension}" in exts for exts, _sigs in allowed.values()):
            raise serializers.ValidationError(
                f"Le contenu de ce fichier ne correspond pas à un vrai fichier .{extension} "
                "(il a peut-être été renommé)."
            )
        raise serializers.ValidationError(f"Type de fichier refusé : seuls les {TYPE_NAMES[kind]} sont acceptés.")
    if not any(name.endswith(ext) for ext in allowed[mime][0]):
        raise serializers.ValidationError("L'extension du fichier ne correspond pas à son contenu.")
    if allowed[mime][1] == [ZIP] and not _valid_office_archive(uploaded, mime):
        raise serializers.ValidationError("Le document bureautique est invalide ou endommagé.")

    digest = hashlib.sha256()
    uploaded.seek(0)
    for chunk in uploaded.chunks():
        digest.update(chunk)
    uploaded.seek(0)
    return mime, digest.hexdigest()


def log_rejected_upload(request, serializer):
    """Trace dans le journal un fichier refusé (type, taille, contenu), sans le conserver."""
    from audit.models import AuditAction
    from audit.services import log_action

    if "file" not in serializer.errors:
        return
    uploaded = request.FILES.get("file")
    log_action(
        request,
        AuditAction.UPLOAD_REJECTED,
        details={
            "fichier": getattr(uploaded, "name", "")[:255],
            "taille": getattr(uploaded, "size", 0),
            "motif": " ".join(str(e) for e in serializer.errors["file"])[:255],
        },
    )


class RejectedUploadLogMixin:
    """À placer avant ModelViewSet : journalise les dépôts de fichiers refusés."""

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        if not serializer.is_valid():
            log_rejected_upload(request, serializer)
            raise serializers.ValidationError(serializer.errors)
        self.perform_create(serializer)
        headers = self.get_success_headers(serializer.data)
        from rest_framework import status
        from rest_framework.response import Response

        return Response(serializer.data, status=status.HTTP_201_CREATED, headers=headers)
