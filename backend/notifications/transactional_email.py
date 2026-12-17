"""Explicitly selected Postmark or Brevo transactional email adapter."""

import json
import os
import re
import socket
from collections.abc import Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.core.exceptions import ValidationError
from django.core.validators import validate_email

from notifications.models import NotificationChannel, NotificationLog
from notifications.providers import ProviderResult


EMAIL_PROVIDER_POSTMARK = "postmark"
EMAIL_PROVIDER_BREVO = "brevo"
POSTMARK_URL = "https://api.postmarkapp.com/email"
BREVO_URL = "https://api.brevo.com/v3/smtp/email"
REQUEST_TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 65_536
MAX_BODY_LENGTH = 100_000
MAX_SUBJECT_LENGTH = 255
SAFE_ERROR_CODE = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


class TransactionalEmailService:
    """Send rendered plain-text email using exactly the selected provider."""

    def __init__(self, provider, api_key, sender, *, timeout=REQUEST_TIMEOUT_SECONDS, http_open=urlopen):
        self.provider = provider
        self.api_key = api_key
        self.sender = sender
        self.timeout = timeout
        self.http_open = http_open

    @classmethod
    def from_environment(cls):
        provider = os.environ.get("EMAIL_PROVIDER", "").strip().lower()
        if provider == EMAIL_PROVIDER_POSTMARK:
            api_key = os.environ.get("POSTMARK_SERVER_TOKEN", "").strip()
            sender = os.environ.get("POSTMARK_FROM_EMAIL", "").strip()
        elif provider == EMAIL_PROVIDER_BREVO:
            api_key = os.environ.get("BREVO_API_KEY", "").strip()
            sender = os.environ.get("BREVO_FROM_EMAIL", "").strip()
        else:
            api_key = ""
            sender = ""
        return cls(provider, api_key, sender)

    @property
    def is_configured(self):
        if self.provider not in {EMAIL_PROVIDER_POSTMARK, EMAIL_PROVIDER_BREVO}:
            return False
        if not self.api_key or len(self.api_key) > 4096 or any(char.isspace() for char in self.api_key):
            return False
        return _valid_email(self.sender)

    def send(self, *, template, message, recipient_context, user=None):
        """Send one rendered email; provider response text is never returned or logged."""
        if not self.is_configured:
            return _failure(
                "provider_not_configured",
                "provider_not_configured",
                "Select and configure one email provider. No message was sent.",
                status=NotificationLog.Status.NOT_CONFIGURED,
            )
        if getattr(template, "channel", None) != NotificationChannel.EMAIL:
            return _failure("invalid_template", "invalid_request", "An email template is required.")
        if getattr(message, "channel", None) != NotificationChannel.EMAIL:
            return _failure("invalid_message", "invalid_request", "A rendered email message is required.")

        recipient = _recipient_email(recipient_context)
        if recipient is None:
            return _failure("invalid_recipient", "invalid_request", "A valid recipient email address is required.")

        subject = getattr(message, "subject", None)
        body = getattr(message, "body", None)
        if (
            not isinstance(subject, str)
            or not subject.strip()
            or len(subject) > MAX_SUBJECT_LENGTH
            or "\r" in subject
            or "\n" in subject
            or not isinstance(body, str)
            or not body.strip()
            or len(body) > MAX_BODY_LENGTH
        ):
            return _failure("invalid_message", "invalid_request", "A valid subject and plain-text body are required.")

        request = self._build_request(recipient, subject.strip(), body)
        try:
            with self.http_open(request, timeout=self.timeout) as response:
                http_status = getattr(response, "status", None)
                if http_status is None:
                    http_status = response.getcode()
                response_data = _read_json(response)
        except HTTPError as exc:
            return _http_failure(self.provider, exc.code, _read_json(exc), self.api_key)
        except (socket.timeout, TimeoutError):
            return _failure("timeout", "timeout", "Transactional email request timed out.")
        except URLError as exc:
            if isinstance(getattr(exc, "reason", None), (socket.timeout, TimeoutError)):
                return _failure("timeout", "timeout", "Transactional email request timed out.")
            return _failure("connection_error", "connection_error", "Could not connect to the selected email provider.")
        except (OSError, ValueError):
            return _failure("connection_error", "connection_error", "Could not connect to the selected email provider.")

        if not isinstance(http_status, int) or not 200 <= http_status < 300:
            return _http_failure(self.provider, http_status, response_data, self.api_key)

        message_id = _message_id(self.provider, response_data)
        if not message_id or self.api_key in message_id:
            return _failure(
                "invalid_provider_response",
                "invalid_response",
                "The email provider returned an unexpected response. The send state is unknown.",
            )
        return ProviderResult(
            status=NotificationLog.Status.ACCEPTED,
            provider_status="accepted",
            provider_message_id=message_id,
            provider_response={"http_status": http_status},
        )

    def _build_request(self, recipient, subject, body):
        if self.provider == EMAIL_PROVIDER_POSTMARK:
            url = POSTMARK_URL
            headers = {"X-Postmark-Server-Token": self.api_key}
            payload = {
                "From": self.sender,
                "To": recipient,
                "Subject": subject,
                "TextBody": body,
                "MessageStream": "outbound",
            }
        elif self.provider == EMAIL_PROVIDER_BREVO:
            url = BREVO_URL
            headers = {"api-key": self.api_key}
            payload = {
                "sender": {"email": self.sender},
                "to": [{"email": recipient}],
                "subject": subject,
                "textContent": body,
            }
        else:
            raise ValueError("An explicit email provider is required.")

        headers.update({"Content-Type": "application/json", "Accept": "application/json"})
        return Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )


def _valid_email(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 254 or "\r" in value or "\n" in value:
        return False
    try:
        validate_email(value)
    except ValidationError:
        return False
    return True


def _recipient_email(recipient_context):
    if not isinstance(recipient_context, Mapping):
        return None
    value = recipient_context.get("email")
    if not _valid_email(value):
        return None
    return value.strip()


def _read_json(response):
    try:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    except (AttributeError, OSError):
        return {}
    if not isinstance(raw, bytes) or len(raw) > MAX_RESPONSE_BYTES:
        return {}
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _message_id(provider, data):
    if not isinstance(data, dict):
        return ""
    key = "MessageID" if provider == EMAIL_PROVIDER_POSTMARK else "messageId"
    value = data.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else ""


def _http_failure(provider, http_status, data, api_key):
    provider_code = None
    if isinstance(data, dict):
        provider_code = data.get("ErrorCode") if provider == EMAIL_PROVIDER_POSTMARK else data.get("code")
    if isinstance(provider_code, (int, float)):
        provider_code = str(int(provider_code))
    if not isinstance(provider_code, str) or not SAFE_ERROR_CODE.fullmatch(provider_code):
        provider_code = ""
    if api_key and api_key in provider_code:
        provider_code = ""

    metadata = {"http_status": http_status} if isinstance(http_status, int) else {}
    if provider_code:
        metadata["provider_error_code"] = provider_code
    if http_status in {401, 403} or (provider == EMAIL_PROVIDER_POSTMARK and provider_code == "10"):
        return _failure("authentication_failed", "authentication_error", "The selected email provider rejected its credentials.", **metadata)
    if http_status == 429:
        return _failure("rate_limited", "rate_limited", "The selected email provider rate limit was reached.", **metadata)
    if isinstance(http_status, int) and http_status >= 500:
        return _failure("provider_unavailable", "provider_error", "The selected email provider is temporarily unavailable.", **metadata)
    return _failure("provider_rejected", "provider_error", "The selected email provider rejected the message.", **metadata)


def _failure(code, provider_status, message, *, status=NotificationLog.Status.FAILED, **metadata):
    return ProviderResult(
        status=status,
        provider_status=provider_status,
        error_details={"code": code, "message": message, **metadata},
    )
