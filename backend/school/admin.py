from django.contrib import admin

from .models import Department, Enrollment, Program, SchoolClass, SchoolYear, Student, Teacher

admin.site.register(SchoolYear)
admin.site.register(Teacher)
admin.site.register(Enrollment)
admin.site.register(Department)
admin.site.register(Program)


@admin.register(SchoolClass)
class SchoolClassAdmin(admin.ModelAdmin):
    list_display = ["name", "level", "school_year", "main_teacher"]
    list_filter = ["school_year", "level"]


@admin.register(Student)
class StudentAdmin(admin.ModelAdmin):
    list_display = ["registration_number", "last_name", "first_name", "school_class", "is_active"]
    list_filter = ["is_active", "school_class__school_year"]
    search_fields = ["registration_number", "last_name", "first_name"]
