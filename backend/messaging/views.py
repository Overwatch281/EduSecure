from django.db import transaction
from django.db.models import F, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from accounts.models import User
from audit.models import AuditAction
from audit.services import log_action

from .access import contact_label, contacts, display_name
from .models import Conversation, Member, Message


class SendThrottle(ScopedRateThrottle):
    """Limite l'envoi de messages (pas la lecture)."""

    def allow_request(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        return super().allow_request(request, view)


def last_from_others(user, ref):
    """Date du dernier message reçu (envoyé par quelqu'un d'autre) dans la conversation `ref`."""
    return (
        Message.objects.filter(conversation=OuterRef(ref))
        .exclude(sender=user)
        .order_by("-created_at")
        .values("created_at")[:1]
    )


class MessageSerializer(serializers.ModelSerializer):
    sender_name = serializers.SerializerMethodField()
    mine = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = ["id", "sender_name", "mine", "body", "created_at"]

    def get_sender_name(self, obj):
        return display_name(obj.sender)

    def get_mine(self, obj):
        return obj.sender_id == self.context["request"].user.id


def _clean_body(value: str) -> str:
    value = (value or "").strip()
    if not value:
        raise serializers.ValidationError("Le message est vide.")
    return value


class ConversationSerializer(serializers.ModelSerializer):
    recipients = serializers.ListField(child=serializers.IntegerField(), write_only=True, min_length=1, max_length=50)
    body = serializers.CharField(write_only=True, max_length=10000)
    participants = serializers.SerializerMethodField()
    unread = serializers.SerializerMethodField()
    last_message = serializers.SerializerMethodField()
    archived = serializers.SerializerMethodField()

    class Meta:
        model = Conversation
        fields = [
            "id",
            "subject",
            "recipients",
            "body",
            "participants",
            "unread",
            "last_message",
            "last_message_at",
            "archived",
            "created_at",
        ]
        read_only_fields = ["last_message_at", "created_at"]

    def validate_subject(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Indiquez un objet.")
        return value

    def validate_body(self, value):
        return _clean_body(value)

    def validate_recipients(self, value):
        user = self.context["request"].user
        ids = set(value) - {user.id}
        if not ids:
            raise serializers.ValidationError("Choisissez au moins un destinataire.")
        allowed = set(contacts(user).filter(pk__in=ids).values_list("pk", flat=True))
        if allowed != ids:
            raise serializers.ValidationError("Vous ne pouvez pas écrire à l'un de ces destinataires.")
        return sorted(ids)

    def _member(self, obj):
        user = self.context["request"].user
        return next((m for m in obj.members.all() if m.user_id == user.id), None)

    def get_participants(self, obj):
        user = self.context["request"].user
        return [display_name(m.user) for m in obj.members.all() if m.user_id != user.id]

    def get_unread(self, obj):
        member = self._member(obj)
        last = getattr(obj, "last_from_others", None)
        if member is None or last is None:
            return False
        return member.last_read_at is None or member.last_read_at < last

    def get_last_message(self, obj):
        last = obj.messages.order_by("-created_at", "-id").select_related("sender").first()
        if last is None:
            return None
        return {"sender_name": display_name(last.sender), "excerpt": last.body[:120]}

    def get_archived(self, obj):
        member = self._member(obj)
        return bool(member and member.archived)


class ConversationDetailSerializer(ConversationSerializer):
    messages = serializers.SerializerMethodField()

    class Meta(ConversationSerializer.Meta):
        fields = ConversationSerializer.Meta.fields + ["messages"]

    def get_messages(self, obj):
        msgs = obj.messages.select_related("sender")
        return MessageSerializer(msgs, many=True, context=self.context).data


class ConversationViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    """Messagerie privée : seuls les participants voient une conversation, direction comprise."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [SendThrottle]
    throttle_scope = "messages"

    def get_queryset(self):
        user = self.request.user
        qs = (
            Conversation.objects.filter(members__user=user)
            .annotate(last_from_others=Subquery(last_from_others(user, "pk")))
            .prefetch_related("members__user")
            .distinct()
        )
        if self.action == "list":
            archived = self.request.query_params.get("archived") == "1"
            qs = qs.filter(members__user=user, members__archived=archived)
        return qs

    def get_serializer_class(self):
        return ConversationDetailSerializer if self.action == "retrieve" else ConversationSerializer

    def retrieve(self, request, *args, **kwargs):
        conversation = self.get_object()
        data = self.get_serializer(conversation).data
        Member.objects.filter(conversation=conversation, user=request.user).update(last_read_at=timezone.now())
        data["unread"] = False
        return Response(data)

    @transaction.atomic
    def perform_create(self, serializer):
        user = self.request.user
        recipients = serializer.validated_data.pop("recipients")
        body = serializer.validated_data.pop("body")
        now = timezone.now()
        conversation = serializer.save(created_by=user, last_message_at=now)
        Member.objects.create(conversation=conversation, user=user, last_read_at=now)
        Member.objects.bulk_create(
            [Member(conversation=conversation, user=u) for u in User.objects.filter(pk__in=recipients)]
        )
        Message.objects.create(conversation=conversation, sender=user, body=body)
        # Le contenu des messages n'est jamais copié dans le journal.
        log_action(self.request, AuditAction.CREATE, target=conversation, details={"destinataires": len(recipients)})

    @action(detail=True, methods=["post"])
    def reply(self, request, pk=None):
        conversation = self.get_object()
        try:
            body = _clean_body(request.data.get("body", ""))
        except serializers.ValidationError as exc:
            raise ValidationError({"body": exc.detail}) from exc
        if len(body) > 10000:
            raise ValidationError({"body": "Message trop long (10 000 caractères au plus)."})
        message = Message.objects.create(conversation=conversation, sender=request.user, body=body)
        Conversation.objects.filter(pk=conversation.pk).update(last_message_at=message.created_at)
        # Une réponse fait réapparaître la conversation chez ceux qui l'avaient archivée.
        conversation.members.update(archived=False)
        conversation.members.filter(user=request.user).update(last_read_at=message.created_at)
        log_action(request, AuditAction.CREATE, target=message, details={"conversation": conversation.pk})
        return Response(MessageSerializer(message, context={"request": request}).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def archive(self, request, pk=None):
        conversation = self.get_object()
        archived = str(request.data.get("archived", "true")).lower() in ("true", "1", "on")
        conversation.members.filter(user=request.user).update(archived=archived)
        return Response({"archived": archived})

    @action(detail=False, methods=["get"])
    def unread_count(self, request):
        count = (
            Member.objects.filter(user=request.user)
            .annotate(last_other=Subquery(last_from_others(request.user, "conversation_id")))
            .filter(last_other__isnull=False)
            .filter(Q(last_read_at__isnull=True) | Q(last_read_at__lt=F("last_other")))
            .count()
        )
        return Response({"count": count})

    @action(detail=False, methods=["get"])
    def contacts(self, request):
        """Recherche de destinataires (`?q=` texte, ou `?ids=1,2` pour préremplir)."""
        qs = contacts(request.user).select_related("student_profile__school_class").prefetch_related("children")
        if ids := request.query_params.get("ids"):
            qs = qs.filter(pk__in=[int(i) for i in ids.split(",") if i.strip().isdigit()][:50])
        else:
            q = request.query_params.get("q", "").strip()
            if len(q) < 2:
                return Response([])
            for word in q.split()[:4]:
                qs = qs.filter(
                    Q(first_name__icontains=word)
                    | Q(last_name__icontains=word)
                    | Q(username__icontains=word)
                    | Q(children__first_name__icontains=word)
                    | Q(children__last_name__icontains=word)
                    | Q(student_profile__school_class__name__icontains=word)
                ).distinct()
        return Response([{"id": u.id, "label": contact_label(u)} for u in qs.order_by("last_name", "first_name")[:20]])
