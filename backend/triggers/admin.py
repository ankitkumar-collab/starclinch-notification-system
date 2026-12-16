from django.contrib import admin

from triggers.models import Trigger


@admin.register(Trigger)
class TriggerAdmin(admin.ModelAdmin):
    list_display = ("name", "key", "is_active", "created_at", "updated_at")
    list_filter = ("is_active",)
    search_fields = ("name", "key", "description")
    readonly_fields = ("created_at", "updated_at")
