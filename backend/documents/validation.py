"""Contrôle des fichiers déposés : taille, type réel (signature) et extension."""

import hashlib

from django.conf import settings
from rest_framework import serializers

# Type MIME -> (extensions acceptées, signatures de début de fichier)
ALLOWED_TYPES = {
    "application/pdf": ({".pdf"}, [b"%PDF-"]),
    "image/jpeg": ({".jpg", ".jpeg"}, [b"\xff\xd8\xff"]),
    "image/png": ({".png"}, [b"\x89PNG\r\n\x1a\n"]),
}


def detect_type(head: bytes) -> str | None:
    for mime, (_ext, signatures) in ALLOWED_TYPES.items():
        if any(head.startswith(sig) for sig in signatures):
            return mime
    return None


def validate_upload(uploaded):
    """Renvoie (type MIME, empreinte SHA-256) ou lève une erreur de validation."""
    max_size = settings.DOCUMENT_MAX_SIZE
    if uploaded.size > max_size:
        raise serializers.ValidationError(f"Fichier trop volumineux (maximum {max_size // (1024 * 1024)} Mo).")
    if uploaded.size == 0:
        raise serializers.ValidationError("Le fichier est vide.")

    uploaded.seek(0)
    mime = detect_type(uploaded.read(16))
    if mime is None:
        raise serializers.ValidationError("Type de fichier refusé : seuls les PDF, JPEG et PNG sont acceptés.")
    name = uploaded.name.lower()
    if not any(name.endswith(ext) for ext in ALLOWED_TYPES[mime][0]):
        raise serializers.ValidationError("L'extension du fichier ne correspond pas à son contenu.")

    digest = hashlib.sha256()
    uploaded.seek(0)
    for chunk in uploaded.chunks():
        digest.update(chunk)
    uploaded.seek(0)
    return mime, digest.hexdigest()
