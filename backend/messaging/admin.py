from django.contrib import admin

from .models import Conversation


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    # Le contenu des messages n'est volontairement pas affiché dans l'administration.
    list_display = ["subject", "created_by", "created_at", "last_message_at"]
    readonly_fields = ["subject", "created_by", "created_at", "last_message_at"]
