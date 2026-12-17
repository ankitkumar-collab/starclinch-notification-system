import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models

from notifications.fields import SanitizedProviderResponseField
from notifications.sanitization import sanitize_provider_response, sanitize_provider_text
from notifications.validators import validate_variable_mappings, validate_whatsapp_template
from triggers.models import Trigger


class NotificationChannel(models.TextChoices):
    WHATSAPP = "whatsapp", "WhatsApp"
    EMAIL = "email", "Email"
    WEB_PUSH = "web_push", "Web Push"


WHATSAPP_PLACEHOLDER_PATTERN = re.compile(r"\{\{([^{}]+)\}\}")
NAMED_PLACEHOLDER_PATTERN = re.compile(r"\{\{([A-Za-z][A-Za-z0-9_]*)\}\}")


def _whatsapp_text_fields(template_data):
    components = template_data.get("components", [])
    if not isinstance(components, list):
        return
    for component in components:
        if isinstance(component, dict):
            if isinstance(component.get("text"), str):
                yield component["text"]
            buttons = component.get("buttons", [])
            if not isinstance(buttons, list):
                continue
            for button in buttons:
                if isinstance(button, dict):
                    for field in ("text", "url"):
                        if isinstance(button.get(field), str):
                            yield button[field]


def _validate_placeholder_mappings(text_values, mappings, *, whatsapp=False):
    text = "\n".join(text_values)
    if whatsapp:
        placeholders = set(WHATSAPP_PLACEHOLDER_PATTERN.findall(text))
        if any(not placeholder.isdigit() or placeholder.startswith("0") for placeholder in placeholders):
            raise ValidationError({"whatsapp_template": "WhatsApp variables must use numbered placeholders such as {{1}}."})
        if placeholders:
            positions = sorted(int(placeholder) for placeholder in placeholders)
            if positions != list(range(1, max(positions) + 1)):
                raise ValidationError({"whatsapp_template": "WhatsApp variable positions must be sequential, starting at {{1}}."})
    else:
        placeholders = set(NAMED_PLACEHOLDER_PATTERN.findall(text))
        if re.search(r"\{\{\d+\}\}", text):
            raise ValidationError({"variable_mappings": "Use named placeholders such as {{first_name}} for this channel."})

    if not isinstance(mappings, dict):
        return
    mapped_placeholders = set(mappings)
    if placeholders != mapped_placeholders:
        raise ValidationError({"variable_mappings": "Mappings must match the placeholders used in the template exactly."})


class NotificationTemplate(models.Model):
    """One channel-specific message template for a trigger."""

    trigger = models.ForeignKey(Trigger, on_delete=models.CASCADE, related_name="templates")
    channel = models.CharField(max_length=16, choices=NotificationChannel.choices)
    title = models.CharField(max_length=160, blank=True)
    subject = models.CharField(max_length=255, blank=True)
    body = models.TextField(blank=True)
    variable_mappings = models.JSONField(default=dict, blank=True, validators=[validate_variable_mappings])
    whatsapp_template = models.JSONField(default=dict, blank=True, validators=[validate_whatsapp_template])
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
        if self.channel not in NotificationChannel.values:
            return

        if self.channel == NotificationChannel.WHATSAPP:
            errors = {}
            if not isinstance(self.whatsapp_template, dict) or not self.whatsapp_template:
                errors["whatsapp_template"] = "WhatsApp templates require an approved provider template record."
            if self.body:
                errors["body"] = "WhatsApp content belongs in the approved template components."
            if self.title:
                errors["title"] = "WhatsApp content belongs in the approved template components."
            if self.subject:
                errors["subject"] = "WhatsApp templates do not use an email subject."
            if isinstance(self.whatsapp_template, dict):
                _validate_placeholder_mappings(
                    _whatsapp_text_fields(self.whatsapp_template),
                    self.variable_mappings,
                    whatsapp=True,
                )
            if errors:
                raise ValidationError(errors)
            return

        errors = {}
        if self.whatsapp_template:
            errors["whatsapp_template"] = "WhatsApp provider data can only be set on WhatsApp templates."
        if not (self.body or "").strip():
            errors["body"] = "Email and Web Push templates require a body."
        if self.channel == NotificationChannel.EMAIL and not (self.subject or "").strip():
            errors["subject"] = "Email templates require a subject."
        if self.channel != NotificationChannel.EMAIL and self.subject:
            errors["subject"] = "Only email templates can have a subject."
        if self.channel == NotificationChannel.WEB_PUSH and not (self.title or "").strip():
            errors["title"] = "Web Push templates require a title."
        if self.channel != NotificationChannel.WEB_PUSH and self.title:
            errors["title"] = "Only Web Push templates can have a title."
        if errors:
            raise ValidationError(errors)

        contents = [self.body]
        if self.channel == NotificationChannel.EMAIL:
            contents.append(self.subject)
        if self.channel == NotificationChannel.WEB_PUSH:
            contents.append(self.title)
        _validate_placeholder_mappings(contents, self.variable_mappings)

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
    provider_message_id = models.CharField(max_length=255, blank=True)
    provider_response = SanitizedProviderResponseField(default=dict, blank=True)
    error_details = SanitizedProviderResponseField(default=dict, blank=True)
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
        self.provider_status = sanitize_provider_text(self.provider_status, max_length=64)
        if self.provider_status and not re.fullmatch(r"[A-Za-z0-9_.-]+", self.provider_status):
            self.provider_status = "sanitized_status"
        self.provider_message_id = sanitize_provider_text(self.provider_message_id)
        self.provider_response = sanitize_provider_response(self.provider_response)
        self.error_details = sanitize_provider_response(self.error_details)
        self.full_clean()
        return super().save(*args, **kwargs)
