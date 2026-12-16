from django.db import models

from notifications.sanitization import sanitize_provider_response


class SanitizedProviderResponseField(models.JSONField):
    """Apply response redaction for normal saves, bulk inserts, and queryset updates."""

    def get_prep_value(self, value):
        return super().get_prep_value(sanitize_provider_response(value))
