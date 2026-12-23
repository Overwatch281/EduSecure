"""Configuration Django d'EduSecure.

Toutes les valeurs sensibles viennent de variables d'environnement.
Voir `.env.example` à la racine du backend.
"""

import os
from datetime import timedelta
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes", "on"}


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in os.environ.get(name, default).split(",") if item.strip()]


DEBUG = env_bool("DJANGO_DEBUG", False)

SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "dev-insecure-key-ne-pas-utiliser-en-production"
    else:
        raise ImproperlyConfigured("DJANGO_SECRET_KEY doit être défini hors mode DEBUG.")

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "rest_framework_simplejwt",
    "rest_framework_simplejwt.token_blacklist",
    "corsheaders",
    "accounts",
    "school",
    "audit",
    "academics",
    "timetable",
    "documents",
    "notifications",
    "backups",
    "courses",
    "messaging",
    "finance",
    "assistant",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# Base de données : PostgreSQL en production via DATABASE_URL, SQLite par défaut en développement.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=60,
    )
}

AUTH_USER_MODEL = "accounts.User"

# Argon2id en premier, comme le recommande le cahier des charges.
PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 12}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "UTC")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# Fichiers déposés : jamais servis directement (pas de MEDIA_URL public), seulement via l'API qui
# vérifie les droits. En production, MEDIA_ROOT doit être hors de la racine web, ou remplacé par S3.
MEDIA_ROOT = Path(os.environ.get("MEDIA_ROOT", BASE_DIR / "media"))
DOCUMENT_MAX_SIZE = int(os.environ.get("DOCUMENT_MAX_SIZE_MB", "5")) * 1024 * 1024
DATA_UPLOAD_MAX_MEMORY_SIZE = DOCUMENT_MAX_SIZE + 1024 * 1024
# Supports de cours (PDF, bureautique, audio, vidéo) : 50 Mo par défaut.
COURSE_FILE_MAX_SIZE = int(os.environ.get("COURSE_FILE_MAX_SIZE_MB", "50")) * 1024 * 1024
# Archives de cours importées (limitées aussi par Nginx et Next.js : 52 Mo).
COURSE_IMPORT_MAX_SIZE = int(os.environ.get("COURSE_IMPORT_MAX_SIZE_MB", "50")) * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_PERMISSIONS = 0o640

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "accounts.authentication.RevocableJWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "EXCEPTION_HANDLER": "config.exceptions.audited_exception_handler",
    "DEFAULT_PAGINATION_CLASS": "config.pagination.DefaultPagination",
    "DEFAULT_THROTTLE_RATES": {
        "login": os.environ.get("LOGIN_THROTTLE_RATE", "10/min"),
        "password_reset": os.environ.get("PASSWORD_RESET_THROTTLE_RATE", "10/hour"),
        "messages": os.environ.get("MESSAGE_THROTTLE_RATE", "30/min"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=int(os.environ.get("JWT_ACCESS_MINUTES", "15"))),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=int(os.environ.get("JWT_REFRESH_DAYS", "1"))),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
}

# Verrouillage temporaire d'un compte après plusieurs échecs de connexion.
LOCKOUT_THRESHOLD = int(os.environ.get("LOCKOUT_THRESHOLD", "5"))
LOCKOUT_MINUTES = int(os.environ.get("LOCKOUT_MINUTES", "15"))

# Clé Fernet (base64, 32 octets) pour les secrets 2FA ; à défaut, dérivée de SECRET_KEY.
FIELD_ENCRYPTION_KEY = os.environ.get("FIELD_ENCRYPTION_KEY", "")

# Sauvegardes chiffrées (Fernet). La clé doit être conservée ailleurs que les sauvegardes.
BACKUP_DIR = os.environ.get("BACKUP_DIR", str(BASE_DIR / "var" / "backups"))
BACKUP_ENCRYPTION_KEY = os.environ.get("BACKUP_ENCRYPTION_KEY", "")
BACKUP_KEEP = int(os.environ.get("BACKUP_KEEP", "14"))

# Adresse de l'interface web, pour les liens envoyés par e-mail.
FRONTEND_URL = os.environ.get("FRONTEND_URL", "http://localhost:3000").rstrip("/")
# Nom imprimé sur les certificats.
SCHOOL_NAME = os.environ.get("SCHOOL_NAME", "EduSecure")
# Mentions imprimées sur le certificat de scolarité.
SCHOOL_ADDRESS = os.environ.get("SCHOOL_ADDRESS", "")
SCHOOL_CITY = os.environ.get("SCHOOL_CITY", "")
SCHOOL_HEAD_NAME = os.environ.get("SCHOOL_HEAD_NAME", "")
SCHOOL_HEAD_TITLE = os.environ.get("SCHOOL_HEAD_TITLE", "Le chef d'établissement")

# Frais de scolarité et paiement en ligne.
PAYMENT_CURRENCY = os.environ.get("PAYMENT_CURRENCY", "XOF")
# "test" : paiement simulé, accepté seulement en développement. Vide : pas de paiement en ligne.
PAYMENT_PROVIDER = os.environ.get("PAYMENT_PROVIDER", "test" if DEBUG else "").lower()
# Autorise le paiement simulé hors mode développement (démonstration uniquement, jamais en production réelle).
PAYMENT_ALLOW_TEST = env_bool("PAYMENT_ALLOW_TEST", False)
PASSWORD_RESET_TIMEOUT = int(os.environ.get("PASSWORD_RESET_TIMEOUT", str(60 * 60)))  # 1 heure

# E-mails : affichés dans la console en développement, envoyés en SMTP sinon.
EMAIL_BACKEND = os.environ.get(
    "EMAIL_BACKEND",
    "django.core.mail.backends.console.EmailBackend" if DEBUG else "django.core.mail.backends.smtp.EmailBackend",
)
EMAIL_HOST = os.environ.get("EMAIL_HOST", "localhost")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "587"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = os.environ.get("EMAIL_HOST_PASSWORD", "")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "EduSecure <no-reply@edusecure.local>")

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:3000")

# En-têtes et cookies sécurisés hors développement.
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "same-origin"
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = True
    # La liste de préchargement HSTS est un engagement à part, laissé au choix de l'établissement.
    SILENCED_SYSTEM_CHECKS = ["security.W021"]
    if not SECURE_SSL_REDIRECT:
        # Derrière Nginx, qui redirige déjà vers HTTPS (voir docker-compose.prod.yml).
        SILENCED_SYSTEM_CHECKS.append("security.W008")

AUDIT_TRUST_X_REAL_IP = env_bool("AUDIT_TRUST_X_REAL_IP", False)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": os.environ.get("DJANGO_LOG_LEVEL", "INFO")},
}

# Assistant conversationnel (API Claude). Sans clé, l'assistant est masqué.
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
ASSISTANT_MODEL = os.environ.get("ASSISTANT_MODEL", "claude-opus-5-6")
ASSISTANT_EFFORT = os.environ.get("ASSISTANT_EFFORT", "low")
