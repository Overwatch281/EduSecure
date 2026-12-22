from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken


class RevocableJWTAuthentication(JWTAuthentication):
    """Refuse les jetons d'accès émis avant « déconnecter tous les appareils » ou une réinitialisation."""

    def get_user(self, validated_token):
        user = super().get_user(validated_token)
        revoked = user.sessions_revoked_at
        if revoked is not None and int(validated_token.get("iat", 0)) < int(revoked.timestamp()):
            raise InvalidToken("Session révoquée.")
        return user
