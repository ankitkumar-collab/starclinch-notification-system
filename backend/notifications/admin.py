from django.contrib import admin

from notifications.models import NotificationLog, NotificationTemplate


@admin.register(NotificationTemplate)
class NotificationTemplateAdmin(admin.ModelAdmin):
    list_display = ("trigger", "channel", "template_name", "is_enabled", "created_at", "updated_at")
    list_filter = ("channel", "is_enabled")
    search_fields = ("trigger__name", "trigger__key", "subject", "body")
    readonly_fields = ("created_at", "updated_at")

    @admin.display(description="Provider template")
    def template_name(self, obj):
        if obj.channel == "whatsapp":
            return obj.whatsapp_template.get("name", "")
        return ""


@admin.register(NotificationLog)
class NotificationLogAdmin(admin.ModelAdmin):
    list_display = ("trigger", "channel", "status", "provider_status", "provider_message_id", "created_at")
    list_filter = ("channel", "status", "created_at")
    search_fields = ("trigger__name", "trigger__key", "provider_status", "provider_message_id")
    readonly_fields = tuple(field.name for field in NotificationLog._meta.fields)
    date_hierarchy = "created_at"

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
