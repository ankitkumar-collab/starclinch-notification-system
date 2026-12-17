from django.conf import settings
from django.db import models


class PushSubscription(models.Model):
    """OneSignal browser subscription associated with an authenticated user."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="push_subscriptions")
    onesignal_subscription_id = models.UUIDField(unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["user", "is_active"], name="push_user_active_idx")]

    def __str__(self):
        return f"OneSignal browser subscription for user {self.user_id} ({'active' if self.is_active else 'inactive'})"
