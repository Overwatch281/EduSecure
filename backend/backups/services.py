"""Sauvegardes chiffrées : base de données (format JSON de Django) et fichiers déposés.

Format d'un fichier .esbk : l'en-tête MAGIC, puis des blocs [longueur sur 4 octets][jeton Fernet].
Chaque bloc chiffre et authentifie 4 Mo d'une archive tar.gz ; un fichier modifié ou tronqué est refusé.
"""

import base64
import hashlib
import io
import json
import os
import re
import shutil
import struct
import tarfile
import tempfile
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.management import call_command
from django.db import connection, transaction
from django.utils import timezone

MAGIC = b"EDUSECURE-BACKUP-1\n"
CHUNK = 4 * 1024 * 1024
NAME_RE = re.compile(r"^edusecure-\d{8}-\d{6}(-\d{1,3})?\.esbk$")
# Tables reconstruites par les migrations, ou sans valeur après une restauration.
EXCLUDED = ["contenttypes", "auth.permission", "sessions", "admin.logentry"]


class BackupError(Exception):
    pass


@dataclass
class BackupInfo:
    name: str
    size: int
    created_at: datetime


def backup_dir() -> Path:
    path = Path(settings.BACKUP_DIR)
    path.mkdir(parents=True, exist_ok=True)
    return path


def _fernet() -> Fernet:
    key = settings.BACKUP_ENCRYPTION_KEY
    if not key:
        if not settings.DEBUG:
            raise BackupError("BACKUP_ENCRYPTION_KEY est obligatoire hors développement.")
        digest = hashlib.sha256(b"edusecure-backup:" + settings.SECRET_KEY.encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    try:
        return Fernet(key)
    except ValueError as exc:
        raise BackupError("BACKUP_ENCRYPTION_KEY n'est pas une clé Fernet valide.") from exc


def _encrypt_file(source, target, fernet: Fernet) -> None:
    target.write(MAGIC)
    while block := source.read(CHUNK):
        token = fernet.encrypt(block)
        target.write(struct.pack(">I", len(token)))
        target.write(token)


def _decrypt_file(source, target, fernet: Fernet) -> None:
    if source.read(len(MAGIC)) != MAGIC:
        raise BackupError("Ce fichier n'est pas une sauvegarde EduSecure.")
    while header := source.read(4):
        if len(header) != 4:
            raise BackupError("Sauvegarde tronquée.")
        (length,) = struct.unpack(">I", header)
        token = source.read(length)
        if len(token) != length:
            raise BackupError("Sauvegarde tronquée.")
        try:
            target.write(fernet.decrypt(token))
        except InvalidToken as exc:
            raise BackupError("Clé incorrecte ou sauvegarde modifiée.") from exc


def _add_bytes(tar: tarfile.TarFile, name: str, data: bytes) -> None:
    info = tarfile.TarInfo(name)
    info.size = len(data)
    info.mtime = int(timezone.now().timestamp())
    tar.addfile(info, io.BytesIO(data))


def create_backup(retention: bool = True) -> BackupInfo:
    """Crée une sauvegarde chiffrée et applique la rétention. Renvoie le fichier créé."""
    fernet = _fernet()
    stamp = timezone.localtime().strftime("%Y%m%d-%H%M%S")
    target = backup_dir() / f"edusecure-{stamp}.esbk"
    suffix = 1
    while target.exists() or target.with_suffix(".part").exists():  # deux sauvegardes dans la même seconde
        suffix += 1
        target = backup_dir() / f"edusecure-{stamp}-{suffix}.esbk"
    media = Path(settings.MEDIA_ROOT)

    data = io.StringIO()
    call_command("dumpdata", natural_foreign=True, natural_primary=True, exclude=EXCLUDED, stdout=data, verbosity=0)
    db_json = data.getvalue().encode()

    with tempfile.TemporaryFile() as plain:
        files = 0
        with tarfile.open(fileobj=plain, mode="w:gz") as tar:
            _add_bytes(tar, "database.json", db_json)
            if media.is_dir():
                for path in sorted(media.rglob("*")):
                    if path.is_file() and not path.is_symlink():
                        tar.add(path, arcname=f"media/{path.relative_to(media).as_posix()}", recursive=False)
                        files += 1
            manifest = {
                "format": 1,
                "created_at": timezone.now().isoformat(),
                "database_sha256": hashlib.sha256(db_json).hexdigest(),
                "media_files": files,
            }
            _add_bytes(tar, "manifest.json", json.dumps(manifest, indent=2).encode())
        plain.seek(0)
        partial = target.with_suffix(".part")
        with open(partial, "wb") as out:
            _encrypt_file(plain, out, fernet)
        os.chmod(partial, 0o600)
        partial.replace(target)

    if retention:
        apply_retention()
    return _info(target)


def _info(path: Path) -> BackupInfo:
    stat = path.stat()
    return BackupInfo(
        path.name, stat.st_size, datetime.fromtimestamp(stat.st_mtime, tz=timezone.get_current_timezone())
    )


def list_backups() -> list[BackupInfo]:
    found = [_info(p) for p in backup_dir().iterdir() if NAME_RE.match(p.name)]
    return sorted(found, key=_order, reverse=True)


def _order(info: BackupInfo) -> tuple[str, int]:
    """Tri par date du nom (et non du fichier, qui change si on le recopie), puis par numéro."""
    match = NAME_RE.match(info.name)
    return info.name[10:25], int(match.group(1)[1:]) if match and match.group(1) else 1


def backup_path(name: str) -> Path:
    """Chemin d'une sauvegarde à partir de son nom, sans possibilité de sortir du dossier."""
    if not NAME_RE.match(name or ""):
        raise BackupError("Nom de sauvegarde invalide.")
    path = backup_dir() / name
    if not path.is_file():
        raise BackupError("Sauvegarde introuvable.")
    return path


def apply_retention() -> list[str]:
    keep = max(1, settings.BACKUP_KEEP)
    removed = []
    for old in list_backups()[keep:]:
        (backup_dir() / old.name).unlink(missing_ok=True)
        removed.append(old.name)
    return removed


def _open_archive(path: Path, workdir: Path) -> tuple[dict, bytes]:
    """Déchiffre et vérifie une sauvegarde dans workdir. Renvoie le manifeste et la base."""
    fernet = _fernet()
    archive = workdir / "archive.tar.gz"
    with open(path, "rb") as source, open(archive, "wb") as out:
        _decrypt_file(source, out, fernet)
    with tarfile.open(archive, "r:gz") as tar:
        # Filtre « data » : refuse les chemins absolus, les « .. » et les liens dangereux.
        tar.extractall(workdir / "content", filter="data")
    content = workdir / "content"
    try:
        manifest = json.loads((content / "manifest.json").read_text())
        db_json = (content / "database.json").read_bytes()
    except (OSError, ValueError) as exc:
        raise BackupError("Sauvegarde incomplète.") from exc
    if hashlib.sha256(db_json).hexdigest() != manifest.get("database_sha256"):
        raise BackupError("L'empreinte de la base ne correspond pas : sauvegarde corrompue.")
    return manifest, db_json


def verify_backup(path: Path) -> dict:
    """Déchiffre la sauvegarde sans rien modifier et résume son contenu."""
    with tempfile.TemporaryDirectory() as tmp:
        manifest, db_json = _open_archive(path, Path(tmp))
        counts: dict[str, int] = {}
        for obj in json.loads(db_json):
            counts[obj["model"]] = counts.get(obj["model"], 0) + 1
    return {**manifest, "objects": counts}


def restore_backup(path: Path) -> dict:
    """Remplace TOUTE la base et les fichiers par le contenu de la sauvegarde."""
    with tempfile.TemporaryDirectory() as tmp:
        workdir = Path(tmp)
        manifest, db_json = _open_archive(path, workdir)
        fixture = workdir / "database.json"
        fixture.write_bytes(db_json)
        with transaction.atomic():
            later_entries = _audit_entries_after(manifest.get("created_at"))
            call_command("flush", interactive=False, verbosity=0)
            call_command("loaddata", str(fixture), verbosity=0)
            _reset_sequences()
            _reinsert_audit_entries(later_entries)

        media = Path(settings.MEDIA_ROOT)
        restored_media = workdir / "content" / "media"
        if media.exists():
            shutil.rmtree(media)
        if restored_media.is_dir():
            shutil.copytree(restored_media, media)
        else:
            media.mkdir(parents=True, exist_ok=True)
    return manifest


def _audit_entries_after(created_at: str | None) -> list[dict]:
    """Entrées du journal postérieures à la sauvegarde : le journal ne doit jamais perdre de trace."""
    from audit.models import AuditLog

    if not created_at:
        return []
    since = datetime.fromisoformat(created_at)
    fields = [f.attname for f in AuditLog._meta.concrete_fields if f.attname != "id"]
    return list(AuditLog.objects.filter(timestamp__gt=since).order_by("id").values(*fields))


def _reinsert_audit_entries(entries: list[dict]) -> None:
    from django.contrib.auth import get_user_model

    from audit.models import AuditLog

    if not entries:
        return
    existing_users = set(get_user_model().objects.values_list("pk", flat=True))
    for data in entries:
        if data.get("user_id") not in existing_users:
            data["user_id"] = None  # compte absent de la sauvegarde ; le nom reste dans « username »
        timestamp = data.pop("timestamp")
        entry = AuditLog.objects.bulk_create([AuditLog(**data)])[0]
        # auto_now_add a posé l'heure actuelle : on remet l'heure d'origine.
        AuditLog.objects.filter(pk=entry.pk).update(timestamp=timestamp)


def _reset_sequences() -> None:
    from django.apps import apps
    from django.core.management.color import no_style

    statements = connection.ops.sequence_reset_sql(no_style(), apps.get_models())
    with connection.cursor() as cursor:
        for sql in statements:
            cursor.execute(sql)
