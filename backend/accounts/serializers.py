from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers

from .models import Role, User


class UserSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, style={"input_type": "password"})

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role",
            "is_active",
            "last_login",
            "is_locked",
            "totp_enabled",
            "password",
        ]
        read_only_fields = ["id", "last_login", "is_locked", "totp_enabled"]

    def validate(self, attrs):
        password = attrs.get("password")
        if self.instance is None and not password:
            raise serializers.ValidationError({"password": "Un mot de passe est obligatoire."})
        if password:
            candidate = self.instance or User(**{k: v for k, v in attrs.items() if k != "password"})
            validate_password(password, user=candidate)
        return attrs

    def validate_role(self, value):
        request = self.context.get("request")
        # Seul un administrateur peut créer ou promouvoir un administrateur.
        if value == Role.ADMIN and request and not (request.user.is_superuser or request.user.role == Role.ADMIN):
            raise serializers.ValidationError("Seul un administrateur peut attribuer ce rôle.")
        return value

    def create(self, validated_data):
        password = validated_data.pop("password")
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        if password:
            instance.set_password(password)
        instance.save()
        return instance


class MeSerializer(serializers.ModelSerializer):
    has_avatar = serializers.SerializerMethodField()
    avatar_version = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "phone",
            "role",
            "totp_enabled",
            "has_avatar",
            "avatar_version",
        ]
        read_only_fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "role",
            "totp_enabled",
            "has_avatar",
            "avatar_version",
        ]

    def get_has_avatar(self, obj) -> bool:
        return bool(obj.avatar)

    def get_avatar_version(self, obj) -> str:
        """Nom aléatoire du fichier : change à chaque nouvelle photo, ce qui évite d'afficher l'ancienne en cache."""
        return obj.avatar.name.rsplit("/", 1)[-1].split(".")[0][:32] if obj.avatar else ""

    def validate_phone(self, value):
        value = value.strip()
        if value and not all(c.isdigit() or c in "+ .-()" for c in value):
            raise serializers.ValidationError("Numéro de téléphone invalide.")
        return value

    def validate_email(self, value):
        value = value.strip().lower()
        if value and User.objects.exclude(pk=self.instance.pk).filter(email__iexact=value).exists():
            raise serializers.ValidationError("Cette adresse e-mail est déjà utilisée.")
        return value


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("Mot de passe actuel incorrect.")
        return value

    def validate_new_password(self, value):
        validate_password(value, user=self.context["request"].user)
        return value


class PasswordResetConfirmSerializer(serializers.Serializer):
    new_password = serializers.CharField(write_only=True)

    def validate_new_password(self, value):
        validate_password(value, user=self.context["user"])
        return value
