"""Briques de sécurité des comptes : identification, verrouillage, double authentification, sessions."""

import base64
import hashlib
import hmac
import time
from datetime import timedelta

import pyotp
import segno
from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.db.models import F
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from .models import User

TOTP_ISSUER = "EduSecure"
TOTP_PERIOD = 30


# --- Identification -------------------------------------------------------------------------


def resolve_user(identifier: str) -> User | None:
    """Retrouve un compte par identifiant, adresse e-mail ou matricule (élève ou enseignant)."""
    identifier = (identifier or "").strip()
    if not identifier or len(identifier) > 254:
        return None
    user = User.objects.filter(username=identifier).first() or User.objects.filter(username__iexact=identifier).first()
    if user:
        return user
    if "@" in identifier:
        matches = list(User.objects.filter(email__iexact=identifier)[:2])
        # Une adresse partagée par deux comptes ne permet pas de savoir lequel est visé.
        return matches[0] if len(matches) == 1 else None
    from school.models import Student, Teacher  # import tardif : school dépend d'accounts

    student = Student.objects.filter(registration_number__iexact=identifier, user__isnull=False).first()
    if student:
        return student.user
    teacher = Teacher.objects.filter(staff_number__iexact=identifier).first()
    return teacher.user if teacher else None


# --- Verrouillage ---------------------------------------------------------------------------


def register_failure(user: User) -> bool:
    """Compte un échec ; verrouille le compte au-delà du seuil. Renvoie True si le compte vient d'être verrouillé."""
    User.objects.filter(pk=user.pk).update(failed_login_count=F("failed_login_count") + 1)
    user.refresh_from_db(fields=["failed_login_count", "locked_until"])
    if user.failed_login_count < settings.LOCKOUT_THRESHOLD:
        return False
    user.locked_until = timezone.now() + timedelta(minutes=settings.LOCKOUT_MINUTES)
    user.failed_login_count = 0
    user.save(update_fields=["locked_until", "failed_login_count"])
    return True


def reset_failures(user: User) -> None:
    if user.failed_login_count or user.locked_until:
        user.failed_login_count = 0
        user.locked_until = None
        user.save(update_fields=["failed_login_count", "locked_until"])


def minutes_left(user: User) -> int:
    seconds = (user.locked_until - timezone.now()).total_seconds() if user.locked_until else 0
    return max(1, int(seconds // 60) + 1)


# --- Chiffrement du secret 2FA --------------------------------------------------------------


def _fernet() -> Fernet:
    key = settings.FIELD_ENCRYPTION_KEY
    if not key:
        # Clé dérivée de SECRET_KEY : changer SECRET_KEY rend les secrets 2FA illisibles.
        digest = hashlib.sha256(b"edusecure-field-encryption:" + settings.SECRET_KEY.encode()).digest()
        key = base64.urlsafe_b64encode(digest).decode()
    return Fernet(key)


def encrypt(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt(value: str) -> str | None:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except (InvalidToken, ValueError):
        return None


# --- Double authentification (TOTP) ---------------------------------------------------------


def start_totp_setup(user: User) -> dict:
    """Génère un nouveau secret (pas encore actif) et de quoi l'ajouter dans une application."""
    secret = pyotp.random_base32()
    user.totp_secret = encrypt(secret)
    user.totp_enabled = False
    user.totp_last_step = 0
    user.save(update_fields=["totp_secret", "totp_enabled", "totp_last_step"])
    uri = pyotp.TOTP(secret, interval=TOTP_PERIOD).provisioning_uri(name=user.username, issuer_name=TOTP_ISSUER)
    return {"secret": secret, "otpauth_uri": uri, "qr_svg": segno.make(uri, error="m").svg_data_uri(scale=4)}


def verify_totp(user: User, code: str) -> bool:
    """Vérifie un code à 6 chiffres (±30 s) et refuse qu'un même code serve deux fois."""
    code = (code or "").replace(" ", "")
    if not user.totp_secret or len(code) != 6 or not code.isdigit():
        return False
    secret = decrypt(user.totp_secret)
    if not secret:
        return False
    totp = pyotp.TOTP(secret, interval=TOTP_PERIOD)
    current = int(time.time()) // TOTP_PERIOD
    for step in (current - 1, current, current + 1):
        if step > user.totp_last_step and hmac.compare_digest(totp.at(step * TOTP_PERIOD), code):
            updated = User.objects.filter(pk=user.pk, totp_last_step__lt=step).update(totp_last_step=step)
            if updated:
                user.totp_last_step = step
                return True
    return False


def disable_totp(user: User) -> None:
    user.totp_secret = ""
    user.totp_enabled = False
    user.totp_last_step = 0
    user.save(update_fields=["totp_secret", "totp_enabled", "totp_last_step"])


# --- Sessions -------------------------------------------------------------------------------


def revoke_all_sessions(user: User) -> int:
    """Révoque tous les jetons du compte : rafraîchissement mis en liste noire, accès refusés aussitôt."""
    user.sessions_revoked_at = timezone.now()
    user.save(update_fields=["sessions_revoked_at"])
    count = 0
    for token in OutstandingToken.objects.filter(user=user, expires_at__gt=timezone.now()):
        _, created = BlacklistedToken.objects.get_or_create(token=token)
        count += created
    return count


def check_unusual_login(user: User, ip: str | None, user_agent: str) -> bool:
    """Prévient l'utilisateur d'une connexion depuis une adresse jamais vue pour son compte."""
    from audit.models import AuditAction, AuditLog
    from notifications.services import notify

    previous = list(
        AuditLog.objects.filter(user=user, action=AuditAction.LOGIN)
        .order_by("-timestamp")
        .values_list("ip_address", flat=True)[1:51]
    )
    if not previous or not ip or ip in previous:
        return False
    device = user_agent[:80] or "appareil inconnu"
    notify(
        [user],
        "Nouvelle connexion à votre compte",
        f"Connexion depuis l'adresse {ip} ({device}). Si ce n'est pas vous, changez votre mot de passe "
        "et déconnectez tous les appareils.",
        "/securite",
    )
    return True
