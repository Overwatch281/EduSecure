from rest_framework import serializers

from accounts.models import Role
from accounts.permissions import has_role
from school.views import visible_classes

from .models import Announcement, Notification


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "title", "body", "link", "is_read", "created_at"]
        read_only_fields = fields


class AnnouncementSerializer(serializers.ModelSerializer):
    audience_label = serializers.CharField(source="get_audience_display", read_only=True)
    class_name = serializers.CharField(source="school_class.name", read_only=True, default=None)
    author_name = serializers.SerializerMethodField()

    class Meta:
        model = Announcement
        fields = [
            "id",
            "title",
            "body",
            "audience",
            "audience_label",
            "school_class",
            "class_name",
            "author_name",
            "created_at",
        ]
        read_only_fields = ["created_at"]

    def get_author_name(self, obj):
        return (obj.author.get_full_name() or obj.author.username) if obj.author else None

    def validate(self, attrs):
        user = self.context["request"].user
        audience = attrs.get("audience", Announcement.Audience.ALL)
        school_class = attrs.get("school_class")
        if audience == Announcement.Audience.CLASS and not school_class:
            raise serializers.ValidationError({"school_class": "Choisissez la classe concernée."})
        if audience != Announcement.Audience.CLASS:
            attrs["school_class"] = None
        if not has_role(user, Role.ADMIN, Role.DIRECTION):
            # Un enseignant n'écrit qu'aux classes où il enseigne.
            if audience != Announcement.Audience.CLASS:
                raise serializers.ValidationError({"audience": "Un enseignant ne peut écrire qu'à une de ses classes."})
            if not visible_classes(user).filter(pk=school_class.pk).exists():
                raise serializers.ValidationError({"school_class": "Vous n'enseignez pas dans cette classe."})
        return attrs
