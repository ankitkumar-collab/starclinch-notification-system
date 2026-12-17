import json
import re

from django.core.exceptions import ValidationError


SENSITIVE_KEY_PARTS = (
    "authorization",
    "token",
    "secret",
    "password",
    "apikey",
    "privatekey",
    "recipient",
    "phone",
    "email",
    "endpoint",
    "p256dh",
    "auth",
)
SENSITIVE_EXACT_KEYS = {"to", "from", "destination", "address"}
BEARER_PATTERN = re.compile(r"(?i)\bBearer\s+[^\s,;]+")
CREDENTIAL_PATTERN = re.compile(r"(?i)\b(token|secret|api[_-]?key|password)\s*[:=]\s*[^\s,;]+")
EMAIL_PATTERN = re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)
PHONE_PATTERN = re.compile(r"(?<!\w)\+?\d[\d ().-]{7,}\d(?!\w)")
MAX_RESPONSE_BYTES = 16_384
MAX_VALUE_LENGTH = 2_048
MAX_CONTAINER_ITEMS = 100
MAX_NESTING_DEPTH = 8


def _is_sensitive_key(key):
    normalized = "".join(character for character in str(key).lower() if character.isalnum())
    return normalized in SENSITIVE_EXACT_KEYS or any(part in normalized for part in SENSITIVE_KEY_PARTS)


def _sanitize(value, depth=0):
    if depth > MAX_NESTING_DEPTH:
        raise ValidationError("Provider response is nested too deeply to store safely.")
    if isinstance(value, dict):
        if len(value) > MAX_CONTAINER_ITEMS:
            raise ValidationError("Provider response contains too many fields to store safely.")
        return {
            str(key)[:128]: _sanitize(item, depth + 1)
            for key, item in value.items()
            if not _is_sensitive_key(key)
        }
    if isinstance(value, list):
        if len(value) > MAX_CONTAINER_ITEMS:
            raise ValidationError("Provider response contains too many items to store safely.")
        return [_sanitize(item, depth + 1) for item in value]
    if isinstance(value, str):
        sanitized = BEARER_PATTERN.sub("Bearer [REDACTED]", value)
        sanitized = CREDENTIAL_PATTERN.sub(lambda match: f"{match.group(1)}=[REDACTED]", sanitized)
        sanitized = EMAIL_PATTERN.sub("[REDACTED_EMAIL]", sanitized)
        sanitized = PHONE_PATTERN.sub("[REDACTED_PHONE]", sanitized)
        return sanitized[:MAX_VALUE_LENGTH]
    if value is None or isinstance(value, (bool, int, float)):
        return value
    raise ValidationError("Provider response must contain JSON-compatible values.")


def sanitize_provider_response(value):
    """Remove credential and recipient data before a provider response is persisted."""
    if not isinstance(value, dict):
        raise ValidationError("Provider response must be a JSON object.")
    sanitized = _sanitize(value)
    if len(json.dumps(sanitized, ensure_ascii=False).encode("utf-8")) > MAX_RESPONSE_BYTES:
        raise ValidationError("Sanitized provider response exceeds the 16 KB storage limit.")
    return sanitized


def sanitize_provider_text(value, *, max_length=255):
    """Redact PII and credentials from scalar provider identifiers before logging."""
    if not isinstance(value, str) or not value:
        return ""
    sanitized = sanitize_provider_response({"value": value}).get("value", "")
    return sanitized[:max_length] if isinstance(sanitized, str) else ""
