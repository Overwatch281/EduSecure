from django.contrib import admin

from .models import Absence, Evaluation, Grade, Subject

admin.site.register(Subject)


@admin.register(Evaluation)
class EvaluationAdmin(admin.ModelAdmin):
    list_display = ["title", "subject", "school_class", "date", "term"]
    list_filter = ["term", "subject", "school_class"]


@admin.register(Grade)
class GradeAdmin(admin.ModelAdmin):
    list_display = ["student", "evaluation", "score", "is_absent"]


@admin.register(Absence)
class AbsenceAdmin(admin.ModelAdmin):
    list_display = ["student", "date", "kind", "is_justified"]
    list_filter = ["kind", "is_justified"]
