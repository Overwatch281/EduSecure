from django.contrib import admin

from .models import TimeSlot


@admin.register(TimeSlot)
class TimeSlotAdmin(admin.ModelAdmin):
    list_display = ["school_class", "weekday", "start_time", "end_time", "subject", "teacher", "room"]
    list_filter = ["weekday", "school_class"]
