from django.contrib import admin

from .models import Course, Resource, Section


@admin.register(Course)
class CourseAdmin(admin.ModelAdmin):
    list_display = ["title", "school_class", "subject", "teacher", "is_published"]
    list_filter = ["is_published", "school_class"]


admin.site.register(Section)
admin.site.register(Resource)
