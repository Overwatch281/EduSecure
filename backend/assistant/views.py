"""Assistant conversationnel : répond aux questions sur la plateforme avec l'API Claude.

Il ne voit que les données que l'utilisateur voit déjà (tableau de bord, factures) et ne peut rien modifier.
Les conversations ne sont pas enregistrées. Sans clé ANTHROPIC_API_KEY, l'assistant est masqué.
"""

import logging

from django.conf import settings
from rest_framework import serializers
from rest_framework.exceptions import NotFound
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from .prompt import guide, user_context

logger = logging.getLogger(__name__)

UNAVAILABLE = "L'assistant est momentanément indisponible. Réessayez dans un instant."


class AssistantThrottle(UserRateThrottle):
    scope = "assistant"
    rate = "20/min"


class MessageSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=["user", "assistant"])
    content = serializers.CharField(max_length=2000, trim_whitespace=True)


class ConversationSerializer(serializers.Serializer):
    messages = MessageSerializer(many=True, min_length=1, max_length=20)

    def validate_messages(self, messages):
        if messages[0]["role"] != "user" or messages[-1]["role"] != "user":
            raise serializers.ValidationError("La conversation doit commencer et finir par une question.")
        if any(a["role"] == b["role"] for a, b in zip(messages, messages[1:], strict=False)):
            raise serializers.ValidationError("Les questions et les réponses doivent alterner.")
        return messages


def enabled():
    return bool(settings.ANTHROPIC_API_KEY)


_client = None


def get_client():
    global _client
    if _client is None:
        import anthropic

        _client = anthropic.Anthropic(api_key=settings.ANTHROPIC_API_KEY, timeout=60, max_retries=2)
    return _client


class AssistantView(APIView):
    def get_throttles(self):
        return [AssistantThrottle()] if self.request.method == "POST" else []

    def get(self, request):
        return Response({"enabled": enabled()})

    def post(self, request):
        if not enabled():
            raise NotFound("Assistant non configuré.")
        data = ConversationSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        import anthropic

        try:
            response = get_client().beta.messages.create(
                model=settings.ASSISTANT_MODEL,
                max_tokens=4000,
                thinking={"type": "adaptive"},
                output_config={"effort": settings.ASSISTANT_EFFORT},
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                system=[
                    # Guide commun, mis en cache ; les données de l'utilisateur viennent après.
                    {"type": "text", "text": guide(), "cache_control": {"type": "ephemeral"}},
                    {"type": "text", "text": user_context(request)},
                ],
                messages=data.validated_data["messages"],
            )
        except anthropic.RateLimitError:
            return Response({"detail": "L'assistant reçoit trop de questions. Réessayez dans une minute."}, status=429)
        except (anthropic.APIStatusError, anthropic.APIConnectionError) as exc:
            logger.warning("Assistant : erreur de l'API Claude (%s)", type(exc).__name__)
            return Response({"detail": UNAVAILABLE}, status=503)

        if response.stop_reason == "refusal":
            reply = "Je ne peux pas répondre à cette question. Je peux en revanche vous aider à utiliser EduSecure."
        else:
            reply = "\n".join(b.text for b in response.content if b.type == "text").strip()
        if not reply:
            return Response({"detail": UNAVAILABLE}, status=503)
        return Response({"reply": reply})
