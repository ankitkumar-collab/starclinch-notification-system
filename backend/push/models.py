import hashlib
import re

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator, URLValidator
from django.db import models


BASE64URL_VALIDATOR = RegexValidator(
    regex=re.compile(r"^[A-Za-z0-9_-]+$"),
    message="Subscription keys must be base64url encoded.",
)


class PushSubscription(models.Model):
    """A browser Web Push subscription owned by a user."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    endpoint = models.URLField(
        max_length=2048,
        validators=[URLValidator(schemes=["https"])],
        help_text="Browser push endpoint. Treat this URL and its keys as credentials.",
    )
    endpoint_hash = models.CharField(max_length=64, unique=True, editable=False)
    p256dh_key = models.CharField(max_length=255, validators=[BASE64URL_VALIDATOR])
    auth_key = models.CharField(max_length=255, validators=[BASE64URL_VALIDATOR])
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_active"], name="push_user_active_idx")]

    def clean(self):
        super().clean()
        if self.endpoint and not self.endpoint.lower().startswith("https://"):
            raise ValidationError({"endpoint": "Web Push endpoints must use HTTPS."})

    def save(self, *args, **kwargs):
        if self.endpoint:
            self.endpoint_hash = hashlib.sha256(self.endpoint.encode("utf-8")).hexdigest()
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"Push subscription for user {self.user_id} ({'active' if self.is_active else 'inactive'})"
