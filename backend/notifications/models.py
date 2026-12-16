from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

from notifications.fields import SanitizedProviderResponseField
from notifications.sanitization import sanitize_provider_response
from notifications.validators import validate_variable_mappings
from triggers.models import Trigger


class NotificationChannel(models.TextChoices):
    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Email"
    WEB_PUSH = "web_push", "Web Push"


class NotificationTemplate(models.Model):
    """One channel-specific message template for a trigger."""

    trigger = models.ForeignKey(Trigger, on_delete=models.CASCADE, related_name="templates")
    channel = models.CharField(max_length=16, choices=NotificationChannel.choices)
    title = models.CharField(max_length=160, blank=True)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField()
    variable_mappings = models.JSONField(default=dict, blank=True, validators=[validate_variable_mappings])
    is_enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["trigger__name", "channel"]
        constraints = [
            models.UniqueConstraint(
                fields=["trigger", "channel"],
                name="uniq_template_trigger_channel",
            ),
            models.CheckConstraint(
                condition=models.Q(channel__in=NotificationChannel.values),
                name="template_channel_valid",
            ),
        ]
        indexes = [models.Index(fields=["channel", "is_enabled"], name="template_channel_enabled_idx")]

    def clean(self):
        super().clean()
        if self.channel == NotificationChannel.EMAIL and not (self.subject or "").strip():
            raise ValidationError({"subject": "Email templates require a subject."})
        if self.channel != NotificationChannel.EMAIL and self.subject:
            raise ValidationError({"subject": "Only email templates can have a subject."})
        if self.channel == NotificationChannel.WEB_PUSH and not (self.title or "").strip():
            raise ValidationError({"title": "Web Push templates require a title."})
        if self.channel != NotificationChannel.WEB_PUSH and self.title:
            raise ValidationError({"title": "Only Web Push templates can have a title."})

    def __str__(self):
        return f"{self.trigger.name} / {self.get_channel_display()}"

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)


class NotificationLog(models.Model):
    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        ACCEPTED = "accepted", "Accepted by provider"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"
        NOT_CONFIGURED = "not_configured", "Provider not configured"

    trigger = models.ForeignKey(Trigger, on_delete=models.PROTECT, related_name="notification_logs")
    template = models.ForeignKey(
        NotificationTemplate,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notification_logs",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="notification_logs",
    )
    channel = models.CharField(max_length=16, choices=NotificationChannel.choices)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    provider_status = models.CharField(
        max_length=64,
        blank=True,
        validators=[RegexValidator(r"^[A-Za-z0-9_.-]*$", "Provider status must be a short code, not response text.")],
    )
    provider_response = SanitizedProviderResponseField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["trigger", "created_at"], name="notiflog_trigger_created_idx"),
            models.Index(fields=["status", "created_at"], name="notiflog_status_created_idx"),
            models.Index(fields=["channel", "created_at"], name="notiflog_channel_created_idx"),
            models.Index(fields=["user", "created_at"], name="notiflog_user_created_idx"),
        ]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(channel__in=NotificationChannel.values),
                name="notiflog_channel_valid",
            ),
            models.CheckConstraint(
                condition=models.Q(status__in=["queued", "accepted", "delivered", "failed", "not_configured"]),
                name="notiflog_status_valid",
            ),
        ]

    def clean(self):
        super().clean()
        if self.template_id and self.trigger_id:
            if self.template.trigger_id != self.trigger_id or self.template.channel != self.channel:
                raise ValidationError("The log template must match its trigger and channel.")

    def __str__(self):
        return f"{self.trigger.key} / {self.channel} / {self.status}"

    def save(self, *args, **kwargs):
        self.provider_response = sanitize_provider_response(self.provider_response)
        self.full_clean()
        return super().save(*args, **kwargs)
