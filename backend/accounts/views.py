import io

from django.conf import settings
from django.contrib.auth import authenticate
from django.contrib.auth.models import update_last_login
from django.contrib.auth.tokens import default_token_generator
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.db.models import Q
from django.http import FileResponse
from django.utils.encoding import force_bytes, force_str
from django.utils.http import urlsafe_base64_decode, urlsafe_base64_encode
from rest_framework import generics, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from audit.models import AuditAction, AuditLog
from audit.services import AuditedModelViewSetMixin, log_action
from notifications.services import notify

from . import security
from .models import Role, User
from .permissions import IsStaffRole
from .serializers import ChangePasswordSerializer, MeSerializer, PasswordResetConfirmSerializer, UserSerializer

GENERIC_LOGIN_ERROR = "Identifiant ou mot de passe incorrect."


class LoginView(APIView):
    """Connexion par identifiant, e-mail ou matricule, avec verrouillage, 2FA et journalisation."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def failed(self, request, identifier, user, reason, detail=GENERIC_LOGIN_ERROR, **extra):
        details = {"username": identifier[:150], "motif": reason}
        log_action(request, AuditAction.LOGIN_FAILED, target=user, details=details, user=None)
        return Response({"detail": detail, **extra}, status=status.HTTP_401_UNAUTHORIZED)

    def post(self, request, *args, **kwargs):
        identifier = str(request.data.get("username", "")).strip()
        password = str(request.data.get("password", ""))
        otp = str(request.data.get("otp", "")).strip()
        user = security.resolve_user(identifier)

        if user is not None and user.is_locked:
            return self.failed(
                request,
                identifier,
                user,
                "compte verrouillé",
                f"Compte temporairement verrouillé après plusieurs échecs. Réessayez dans "
                f"{security.minutes_left(user)} minute(s) ou contactez l'administration.",
                locked=True,
            )

        authenticated = authenticate(request, username=user.username, password=password) if user else None
        if authenticated is None:
            if user is None:
                return self.failed(request, identifier, None, "identifiant inconnu")
            return self.register_failure(request, identifier, user, "mot de passe incorrect")

        if authenticated.totp_enabled:
            if not otp:
                # Le mot de passe est bon : on demande le code, sans compter d'échec.
                return Response(
                    {"detail": "Saisissez le code de votre application d'authentification.", "otp_required": True},
                    status=status.HTTP_401_UNAUTHORIZED,
                )
            if not security.verify_totp(authenticated, otp):
                return self.register_failure(
                    request,
                    identifier,
                    authenticated,
                    "code 2FA incorrect",
                    "Code de vérification incorrect.",
                    otp_required=True,
                )

        security.reset_failures(authenticated)
        refresh = RefreshToken.for_user(authenticated)
        update_last_login(None, authenticated)
        entry = log_action(request, AuditAction.LOGIN, user=authenticated)
        security.check_unusual_login(authenticated, entry.ip_address, entry.user_agent)
        return Response({"access": str(refresh.access_token), "refresh": str(refresh)}, status=status.HTTP_200_OK)

    def register_failure(self, request, identifier, user, reason, detail=GENERIC_LOGIN_ERROR, **extra):
        just_locked = security.register_failure(user)
        if just_locked:
            # On l'annonce dès cette tentative, pas seulement à la suivante.
            detail = (
                f"Trop d'échecs : compte verrouillé {settings.LOCKOUT_MINUTES} minutes. "
                "Réessayez plus tard ou contactez l'administration."
            )
            extra = {"locked": True}
        response = self.failed(request, identifier, user, reason, detail, **extra)
        if just_locked:
            log_action(
                request,
                AuditAction.ACCOUNT_LOCKED,
                target=user,
                user=None,
                details={"minutes": settings.LOCKOUT_MINUTES},
            )
            notify(
                [user],
                "Compte verrouillé temporairement",
                f"Trop d'échecs de connexion : votre compte est bloqué {settings.LOCKOUT_MINUTES} minutes. "
                "Si ce n'était pas vous, changez votre mot de passe.",
                "/securite",
            )
        return response


class LogoutView(APIView):
    """Révoque le jeton de rafraîchissement."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        try:
            RefreshToken(request.data.get("refresh", "")).blacklist()
        except TokenError:
            return Response({"detail": "Jeton invalide."}, status=status.HTTP_400_BAD_REQUEST)
        log_action(request, AuditAction.LOGOUT)
        return Response(status=status.HTTP_205_RESET_CONTENT)


PROFILE_LABELS = {"email": "e-mail", "phone": "téléphone"}


class MeView(generics.RetrieveUpdateAPIView):
    """Mon profil : lecture, et modification de l'e-mail et du téléphone (le nom est géré par l'établissement)."""

    serializer_class = MeSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user

    def perform_update(self, serializer):
        before = {f: getattr(self.request.user, f) for f in ("email", "phone")}
        serializer.save()
        changed = [f for f, v in before.items() if getattr(self.request.user, f) != v]
        if changed:
            log_action(
                self.request,
                AuditAction.UPDATE,
                target=self.request.user,
                details={"profil": [PROFILE_LABELS.get(f, f) for f in changed]},
            )


AVATAR_MAX_SIZE = 3 * 1024 * 1024
AVATAR_SIDE = 256


class AvatarView(APIView):
    """Photo de profil, ré-encodée en JPEG carré de 256 px : métadonnées et contenu caché sont retirés."""

    parser_classes = [MultiPartParser]

    def get(self, request):
        user = request.user
        if not user.avatar:
            raise NotFound("Pas de photo de profil.")
        response = FileResponse(user.avatar.open("rb"), content_type="image/jpeg")
        response["Cache-Control"] = "private, max-age=300"
        response["X-Content-Type-Options"] = "nosniff"
        return response

    def put(self, request):
        upload = request.FILES.get("avatar")
        if upload is None:
            raise ValidationError({"avatar": "Choisissez une image."})
        if upload.size > AVATAR_MAX_SIZE:
            raise ValidationError({"avatar": "Image trop lourde (3 Mo au plus)."})
        try:
            from PIL import Image, ImageOps

            Image.MAX_IMAGE_PIXELS = 40_000_000
            with Image.open(upload) as img:
                if img.format not in {"JPEG", "PNG", "WEBP"}:
                    raise ValidationError({"avatar": "Formats acceptés : JPEG, PNG ou WebP."})
                img = ImageOps.exif_transpose(img).convert("RGB")
                img = ImageOps.fit(img, (AVATAR_SIDE, AVATAR_SIDE), Image.Resampling.LANCZOS)
                out = io.BytesIO()
                img.save(out, "JPEG", quality=88)
        except ValidationError:
            raise
        except Exception:
            raise ValidationError({"avatar": "Ce fichier n'est pas une image lisible."}) from None
        user = request.user
        old = user.avatar.name if user.avatar else None
        user.avatar.save("photo.jpg", ContentFile(out.getvalue()), save=True)
        if old:
            user.avatar.storage.delete(old)
        log_action(request, AuditAction.UPDATE, target=user, details={"profil": ["photo"]})
        return Response({"has_avatar": True})

    post = put  # envoi de formulaire classique

    def delete(self, request):
        user = request.user
        if user.avatar:
            user.avatar.delete(save=True)
            log_action(request, AuditAction.UPDATE, target=user, details={"profil": ["photo retirée"]})
        return Response(status=204)


class ChangePasswordView(APIView):
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        log_action(request, AuditAction.PASSWORD_CHANGE, target=request.user)
        return Response({"detail": "Mot de passe modifié."})


class UserViewSet(AuditedModelViewSetMixin, viewsets.ModelViewSet):
    """Gestion des comptes, réservée à l'administration et à la direction."""

    serializer_class = UserSerializer
    permission_classes = [IsStaffRole]

    def get_queryset(self):
        qs = User.objects.all()
        role = self.request.query_params.get("role")
        if role in Role.values:
            qs = qs.filter(role=role)
        if q := " ".join(str(self.request.query_params.get("q", "")).split())[:80]:
            qs = qs.filter(
                Q(username__icontains=q)
                | Q(first_name__icontains=q)
                | Q(last_name__icontains=q)
                | Q(email__icontains=q)
            )
        # La direction ne voit pas les comptes administrateurs.
        if not (self.request.user.is_superuser or self.request.user.role == Role.ADMIN):
            qs = qs.exclude(role=Role.ADMIN).exclude(is_superuser=True)
        return qs

    def perform_update(self, serializer):
        data = serializer.validated_data
        was_active = serializer.instance.is_active
        if was_active and data.get("is_active") is False:
            user = serializer.save()
            security.revoke_all_sessions(user)
            log_action(self.request, AuditAction.DEACTIVATE, target=user)
        elif not was_active and data.get("is_active") is True and set(data) == {"is_active"}:
            user = serializer.save()
            log_action(self.request, AuditAction.REACTIVATE, target=user)
        elif set(data) == {"password"}:
            user = serializer.save()
            # Nouveau mot de passe donné par l'administration : les sessions en cours sont fermées.
            security.revoke_all_sessions(user)
            log_action(self.request, AuditAction.PASSWORD_CHANGE, target=user, details={"par": "administration"})
        else:
            super().perform_update(serializer)

    def perform_destroy(self, instance):
        # On désactive plutôt que de supprimer, pour garder l'historique.
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        security.revoke_all_sessions(instance)
        log_action(self.request, AuditAction.DEACTIVATE, target=instance)

    @action(detail=True, methods=["post"])
    def unlock(self, request, pk=None):
        user = self.get_object()
        security.reset_failures(user)
        log_action(request, AuditAction.ACCOUNT_UNLOCKED, target=user)
        return Response({"detail": "Compte déverrouillé."})

    @action(detail=True, methods=["post"], url_path="reset-2fa")
    def reset_2fa(self, request, pk=None):
        """Pour un utilisateur qui a perdu son téléphone : il pourra réactiver la 2FA ensuite."""
        user = self.get_object()
        security.disable_totp(user)
        security.revoke_all_sessions(user)
        log_action(request, AuditAction.TWO_FACTOR_DISABLED, target=user, details={"par": "administration"})
        return Response({"detail": "Double authentification désactivée pour ce compte."})


class PasswordResetRequestView(APIView):
    """Envoie un lien de réinitialisation. La réponse est identique que l'adresse existe ou non."""

    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        email = str(request.data.get("email", "")).strip()[:254]
        users = list(User.objects.filter(email__iexact=email, is_active=True)[:2]) if "@" in email else []
        if len(users) == 1:
            user = users[0]
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            link = f"{settings.FRONTEND_URL}/mot-de-passe/reinitialiser?uid={uid}&token={token}"
            minutes = settings.PASSWORD_RESET_TIMEOUT // 60
            send_mail(
                "EduSecure : réinitialisation de votre mot de passe",
                f"Bonjour {user.get_full_name() or user.username},\n\n"
                f"Pour choisir un nouveau mot de passe, ouvrez ce lien (valable {minutes} minutes, une seule fois) :\n"
                f"{link}\n\nSi vous n'avez rien demandé, ignorez ce message : votre mot de passe ne change pas.",
                None,
                [user.email],
            )
            log_action(request, AuditAction.PASSWORD_RESET, target=user, user=None, details={"etape": "demande"})
        return Response(
            {"detail": "Si un compte correspond à cette adresse, un lien de réinitialisation vient d'être envoyé."}
        )


class PasswordResetConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password_reset"

    def post(self, request):
        invalid = Response(
            {"detail": "Ce lien est invalide ou a expiré. Faites une nouvelle demande."},
            status=status.HTTP_400_BAD_REQUEST,
        )
        try:
            pk = force_str(urlsafe_base64_decode(str(request.data.get("uid", ""))))
            user = User.objects.get(pk=int(pk), is_active=True)
        except (ValueError, TypeError, OverflowError, User.DoesNotExist):
            return invalid
        if not default_token_generator.check_token(user, str(request.data.get("token", ""))):
            log_action(request, AuditAction.PASSWORD_RESET, target=user, user=None, details={"etape": "lien refusé"})
            return invalid
        serializer = PasswordResetConfirmSerializer(data=request.data, context={"user": user})
        serializer.is_valid(raise_exception=True)
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        security.reset_failures(user)
        security.revoke_all_sessions(user)
        log_action(
            request, AuditAction.PASSWORD_RESET, target=user, user=None, details={"etape": "nouveau mot de passe"}
        )
        return Response({"detail": "Mot de passe modifié. Vous pouvez vous connecter."})


class TwoFactorSetupView(APIView):
    def post(self, request):
        if request.user.totp_enabled:
            return Response(
                {"detail": "La double authentification est déjà active."}, status=status.HTTP_400_BAD_REQUEST
            )
        return Response(security.start_totp_setup(request.user))


class CodeSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=10)
    password = serializers.CharField(required=False, allow_blank=True)


class TwoFactorEnableView(APIView):
    def post(self, request):
        data = CodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = request.user
        if user.totp_enabled or not user.totp_secret:
            return Response({"detail": "Commencez par générer un code QR."}, status=status.HTTP_400_BAD_REQUEST)
        if not security.verify_totp(user, data.validated_data["code"]):
            return Response({"code": ["Code incorrect. Vérifiez l'heure de votre téléphone."]}, status=400)
        user.totp_enabled = True
        user.save(update_fields=["totp_enabled"])
        log_action(request, AuditAction.TWO_FACTOR_ENABLED, target=user)
        return Response({"detail": "Double authentification activée."})


class TwoFactorDisableView(APIView):
    def post(self, request):
        data = CodeSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        user = request.user
        if not user.totp_enabled:
            return Response({"detail": "La double authentification n'est pas active."}, status=400)
        if not user.check_password(data.validated_data.get("password", "")):
            return Response({"password": ["Mot de passe incorrect."]}, status=400)
        if not security.verify_totp(user, data.validated_data["code"]):
            return Response({"code": ["Code incorrect."]}, status=400)
        security.disable_totp(user)
        log_action(request, AuditAction.TWO_FACTOR_DISABLED, target=user)
        return Response({"detail": "Double authentification désactivée."})


class LoginHistoryView(APIView):
    """Les 20 dernières connexions et tentatives sur le compte de l'utilisateur."""

    def get(self, request):
        user = request.user
        entries = AuditLog.objects.filter(
            Q(user=user, action=AuditAction.LOGIN)
            | Q(
                target_type=User._meta.label,
                target_id=str(user.pk),
                action__in=[AuditAction.LOGIN_FAILED, AuditAction.ACCOUNT_LOCKED],
            )
        ).order_by("-timestamp")[:20]
        return Response(
            [
                {
                    "timestamp": e.timestamp,
                    "action": e.action,
                    "action_label": e.get_action_display(),
                    "ip_address": e.ip_address,
                    "user_agent": e.user_agent,
                }
                for e in entries
            ]
        )


class LogoutAllView(APIView):
    def post(self, request):
        count = security.revoke_all_sessions(request.user)
        log_action(request, AuditAction.SESSIONS_REVOKED, target=request.user, details={"jetons": count})
        return Response({"detail": "Tous les appareils ont été déconnectés."})
