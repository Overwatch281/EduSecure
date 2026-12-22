from django.conf import settings
from django.db import models


class Conversation(models.Model):
    """Échange privé entre deux personnes ou plus."""

    subject = models.CharField("objet", max_length=150)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+", verbose_name="créée par"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    last_message_at = models.DateTimeField("dernier message", null=True, blank=True)

    class Meta:
        verbose_name = "conversation"
        ordering = ["-last_message_at", "-id"]

    def __str__(self) -> str:
        return self.subject


class Member(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations")
    last_read_at = models.DateTimeField("lu jusqu'au", null=True, blank=True)
    archived = models.BooleanField("archivée", default=False)

    class Meta:
        verbose_name = "participant"
        constraints = [models.UniqueConstraint(fields=["conversation", "user"], name="unique_conversation_member")]


class Message(models.Model):
    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+", verbose_name="expéditeur"
    )
    body = models.TextField("message", max_length=10000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "message"
        ordering = ["created_at", "id"]

    def __str__(self) -> str:
        return f"Message n° {self.pk}"
