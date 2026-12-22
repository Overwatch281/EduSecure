"""Forum de cours : discussions et réponses."""

from django.db import transaction
from django.db.models import Count
from django.utils import timezone
from rest_framework import mixins, serializers, viewsets
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated

from accounts.models import Role
from audit.models import AuditAction
from audit.services import log_action
from notifications.services import notify

from .access import is_staff, visible_courses
from .models import Course, Discussion, Post


def can_moderate(user, course) -> bool:
    """La direction et les enseignants qui voient le cours (épingler, fermer, supprimer)."""
    return is_staff(user) or user.role == Role.TEACHER


def can_post(user) -> bool:
    """Les parents lisent le forum mais n'y écrivent pas."""
    return user.role != Role.PARENT


def author_name(user) -> str:
    if user is None:
        return "Compte supprimé"
    return f"{user.first_name} {user.last_name}".strip() or user.username


def course_members(course):
    """Élèves de la classe et enseignant du cours."""
    users = []
    if course.is_published:
        users = [s.user for s in course.school_class.students.filter(is_active=True).select_related("user") if s.user]
    if course.teacher_id:
        users.append(course.teacher.user)
    return users


class PostSerializer(serializers.ModelSerializer):
    author_name = serializers.SerializerMethodField()
    author_role = serializers.SerializerMethodField()
    can_edit = serializers.SerializerMethodField()
    can_delete = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = [
            "id",
            "discussion",
            "author_name",
            "author_role",
            "body",
            "created_at",
            "edited_at",
            "can_edit",
            "can_delete",
        ]
        read_only_fields = ["created_at", "edited_at"]

    def validate_body(self, value):
        if not value.strip():
            raise serializers.ValidationError("Le message est vide.")
        return value.strip()

    def get_author_name(self, obj):
        return author_name(obj.author)

    def get_author_role(self, obj):
        return obj.author.get_role_display() if obj.author else ""

    def get_can_edit(self, obj):
        user = self.context["request"].user
        return obj.author_id == user.id and (not obj.discussion.is_locked or can_moderate(user, obj.discussion.course))

    def get_can_delete(self, obj):
        user = self.context["request"].user
        first = self.context.get("first_post_id")
        if first is not None and obj.id == first:
            return False
        return obj.author_id == user.id or can_moderate(user, obj.discussion.course)


class DiscussionSerializer(serializers.ModelSerializer):
    course = serializers.PrimaryKeyRelatedField(queryset=Course.objects.all())
    body = serializers.CharField(write_only=True, max_length=10000, required=False)
    author_name = serializers.SerializerMethodField()
    reply_count = serializers.SerializerMethodField()

    class Meta:
        model = Discussion
        fields = [
            "id",
            "course",
            "title",
            "body",
            "author_name",
            "is_pinned",
            "is_locked",
            "created_at",
            "last_post_at",
            "reply_count",
        ]
        read_only_fields = ["created_at", "last_post_at"]

    def validate_title(self, value):
        if not value.strip():
            raise serializers.ValidationError("Le sujet est vide.")
        return value.strip()

    def get_author_name(self, obj):
        return author_name(obj.author)

    def get_reply_count(self, obj):
        count = getattr(obj, "post_count", None)
        if count is None:
            count = obj.posts.count()
        return max(count - 1, 0)


class DiscussionDetailSerializer(DiscussionSerializer):
    posts = serializers.SerializerMethodField()
    can_moderate = serializers.SerializerMethodField()
    can_reply = serializers.SerializerMethodField()

    class Meta(DiscussionSerializer.Meta):
        fields = DiscussionSerializer.Meta.fields + ["posts", "can_moderate", "can_reply"]

    def get_posts(self, obj):
        posts = list(obj.posts.select_related("author", "discussion__course"))
        context = {**self.context, "first_post_id": posts[0].id if posts else None}
        return PostSerializer(posts, many=True, context=context).data

    def get_can_moderate(self, obj):
        return can_moderate(self.context["request"].user, obj.course)

    def get_can_reply(self, obj):
        user = self.context["request"].user
        return can_post(user) and (not obj.is_locked or can_moderate(user, obj.course))


class DiscussionViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        qs = Discussion.objects.filter(course__in=visible_courses(self.request.user)).select_related("author", "course")
        if (course := self.request.query_params.get("course")) and course.isdigit():
            qs = qs.filter(course_id=course)
        return qs.annotate(post_count=Count("posts")).order_by("-is_pinned", "-last_post_at", "-id")

    def get_serializer_class(self):
        return DiscussionDetailSerializer if self.action == "retrieve" else DiscussionSerializer

    @transaction.atomic
    def perform_create(self, serializer):
        user = self.request.user
        course = serializer.validated_data["course"]
        if not visible_courses(user).filter(pk=course.pk).exists():
            raise PermissionDenied("Vous n'avez pas accès à ce cours.")
        if not can_post(user):
            raise PermissionDenied("Les parents peuvent lire le forum mais pas y écrire.")
        body = serializer.validated_data.pop("body", "").strip()
        if not body:
            raise ValidationError({"body": "Écrivez un message pour lancer la discussion."})
        moderator = can_moderate(user, course)
        extra = {} if moderator else {"is_pinned": False, "is_locked": False}
        discussion = serializer.save(author=user, **extra)
        Post.objects.create(discussion=discussion, author=user, body=body)
        log_action(self.request, AuditAction.CREATE, target=discussion)
        others = [u for u in course_members(course) if u.pk != user.pk]
        notify(others, f"Forum : {discussion.title}", course.title, f"/cours/{course.pk}/forum/{discussion.pk}")

    def perform_update(self, serializer):
        discussion = serializer.instance
        if not can_moderate(self.request.user, discussion.course):
            raise PermissionDenied("Seuls les enseignants et la direction modèrent le forum.")
        serializer.validated_data.pop("body", None)
        serializer.validated_data.pop("course", None)
        before = {k: getattr(discussion, k) for k in ("title", "is_pinned", "is_locked")}
        serializer.save()
        changes = {
            k: {"avant": str(v), "après": str(getattr(discussion, k))}
            for k, v in before.items()
            if getattr(discussion, k) != v
        }
        log_action(self.request, AuditAction.UPDATE, target=discussion, details={"changements": changes})

    def perform_destroy(self, instance):
        if not can_moderate(self.request.user, instance.course):
            raise PermissionDenied("Seuls les enseignants et la direction peuvent supprimer une discussion.")
        log_action(self.request, AuditAction.DELETE, target=instance)
        instance.delete()


class PostViewSet(mixins.CreateModelMixin, mixins.UpdateModelMixin, mixins.DestroyModelMixin, viewsets.GenericViewSet):
    serializer_class = PostSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return Post.objects.filter(discussion__course__in=visible_courses(self.request.user)).select_related(
            "discussion__course", "author"
        )

    def perform_create(self, serializer):
        user = self.request.user
        discussion = serializer.validated_data["discussion"]
        course = discussion.course
        if not visible_courses(user).filter(pk=course.pk).exists():
            raise PermissionDenied("Vous n'avez pas accès à ce cours.")
        if not can_post(user):
            raise PermissionDenied("Les parents peuvent lire le forum mais pas y écrire.")
        if discussion.is_locked and not can_moderate(user, course):
            raise ValidationError({"detail": "Cette discussion est fermée."})
        post = serializer.save(author=user)
        Discussion.objects.filter(pk=discussion.pk).update(last_post_at=post.created_at)
        log_action(self.request, AuditAction.CREATE, target=post)
        participants = {p.author for p in discussion.posts.select_related("author") if p.author}
        if course.teacher_id:
            participants.add(course.teacher.user)
        notify(
            [u for u in participants if u.pk != user.pk],
            f"Nouvelle réponse : {discussion.title}",
            f"{author_name(user)} · {course.title}",
            f"/cours/{course.pk}/forum/{discussion.pk}",
        )

    def perform_update(self, serializer):
        post = serializer.instance
        if post.author_id != self.request.user.id:
            raise PermissionDenied("Vous ne pouvez modifier que vos propres messages.")
        if post.discussion.is_locked and not can_moderate(self.request.user, post.discussion.course):
            raise ValidationError({"detail": "Cette discussion est fermée."})
        serializer.validated_data.pop("discussion", None)
        serializer.save(edited_at=timezone.now())
        log_action(self.request, AuditAction.UPDATE, target=post)

    def perform_destroy(self, instance):
        user = self.request.user
        if instance.author_id != user.id and not can_moderate(user, instance.discussion.course):
            raise PermissionDenied("Vous ne pouvez supprimer que vos propres messages.")
        if instance.discussion.posts.order_by("created_at", "id").first().pk == instance.pk:
            raise ValidationError({"detail": "Le premier message ne se supprime pas : supprimez la discussion."})
        log_action(self.request, AuditAction.DELETE, target=instance)
        instance.delete()
