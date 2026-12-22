from rest_framework import generics, status, viewsets
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from audit.models import AuditAction
from audit.services import AuditedModelViewSetMixin, log_action

from .models import Role, User
from .permissions import IsStaffRole
from .serializers import ChangePasswordSerializer, MeSerializer, UserSerializer


class LoginView(TokenObtainPairView):
    """Connexion par identifiant et mot de passe, limitée en fréquence et journalisée."""

    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request, *args, **kwargs):
        serializer = TokenObtainPairSerializer(data=request.data, context={"request": request})
        try:
            serializer.is_valid(raise_exception=True)
        except (AuthenticationFailed, ValidationError):
            username = str(request.data.get("username", ""))[:150]
            log_action(request, AuditAction.LOGIN_FAILED, details={"username": username}, user=None)
            return Response(
                {"detail": "Identifiant ou mot de passe incorrect."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        log_action(request, AuditAction.LOGIN, user=serializer.user)
        return Response(serializer.validated_data, status=status.HTTP_200_OK)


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


class MeView(generics.RetrieveAPIView):
    serializer_class = MeSerializer

    def get_object(self):
        return self.request.user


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
        # La direction ne voit pas les comptes administrateurs.
        if not (self.request.user.is_superuser or self.request.user.role == Role.ADMIN):
            qs = qs.exclude(role=Role.ADMIN).exclude(is_superuser=True)
        return qs

    def perform_destroy(self, instance):
        # On désactive plutôt que de supprimer, pour garder l'historique.
        instance.is_active = False
        instance.save(update_fields=["is_active"])
        log_action(self.request, AuditAction.DEACTIVATE, target=instance)
