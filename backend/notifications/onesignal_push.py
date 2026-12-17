"""OneSignal REST API adapter for browser-only Web Push."""

import json
import os
import re
import socket
import uuid
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from notifications.models import NotificationChannel, NotificationLog
from notifications.providers import ProviderResult
from push.models import PushSubscription


ONESIGNAL_MESSAGES_URL = "https://api.onesignal.com/notifications"
REQUEST_TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 65_536
MAX_TARGETS = 20_000
MAX_TITLE_LENGTH = 160
MAX_BODY_LENGTH = 4_000
SAFE_CODE_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
INVALID_SUBSCRIPTION_TEXT = ("no valid subscriptions", "no subscriptions", "invalid subscription", "subscription not found")


class OneSignalWebPushService:
    """Send title/body to a user's active OneSignal web subscriptions."""

    def __init__(self, app_id, rest_api_key, *, timeout=REQUEST_TIMEOUT_SECONDS, http_open=urlopen):
        self.app_id = app_id
        self.rest_api_key = rest_api_key
        self.timeout = timeout
        self.http_open = http_open

    @classmethod
    def from_environment(cls):
        return cls(
            os.environ.get("ONESIGNAL_APP_ID", "").strip(),
            os.environ.get("ONESIGNAL_REST_API_KEY", "").strip(),
        )

    @property
    def is_configured(self):
        if not isinstance(self.app_id, str) or not isinstance(self.rest_api_key, str):
            return False
        try:
            uuid.UUID(self.app_id)
        except (ValueError, AttributeError):
            return False
        return bool(
            self.rest_api_key
            and len(self.rest_api_key) <= 4096
            and not any(character.isspace() for character in self.rest_api_key)
        )

    def send(self, *, template, message, recipient_context=None, user=None):
        if not self.is_configured:
            return _failure(
                "provider_not_configured",
                "provider_not_configured",
                "OneSignal is not configured. No notification was sent.",
                status=NotificationLog.Status.NOT_CONFIGURED,
            )
        if getattr(template, "channel", None) != NotificationChannel.WEB_PUSH:
            return _failure("invalid_template", "invalid_request", "A Web Push template is required.")
        if getattr(message, "channel", None) != NotificationChannel.WEB_PUSH:
            return _failure("invalid_message", "invalid_request", "A rendered Web Push message is required.")
        if not getattr(user, "is_authenticated", False):
            return _failure("invalid_user", "invalid_request", "An authenticated user is required for Web Push.")

        title = getattr(message, "title", None)
        body = getattr(message, "body", None)
        if (
            not isinstance(title, str)
            or not title.strip()
            or len(title) > MAX_TITLE_LENGTH
            or not isinstance(body, str)
            or not body.strip()
            or len(body) > MAX_BODY_LENGTH
        ):
            return _failure("invalid_message", "invalid_request", "A valid notification title and body are required.")

        subscriptions = list(
            PushSubscription.objects.filter(user=user, is_active=True).order_by("created_at")
        )
        if not subscriptions:
            return _failure("unsubscribed", "unsubscribed", "This user has no active browser push subscriptions.")
        if len(subscriptions) > MAX_TARGETS:
            return _failure("too_many_subscriptions", "invalid_request", "Too many browser subscriptions are registered.")

        request_data = {
            "app_id": self.app_id,
            "target_channel": "push",
            "isAnyWeb": True,
            "include_subscription_ids": [str(subscription.onesignal_subscription_id) for subscription in subscriptions],
            "headings": {"en": title.strip()},
            "contents": {"en": body.strip()},
        }
        request = Request(
            ONESIGNAL_MESSAGES_URL,
            data=json.dumps(request_data, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Key {self.rest_api_key}",
                "Content-Type": "application/json; charset=utf-8",
                "Accept": "application/json",
            },
            method="POST",
        )

        try:
            with self.http_open(request, timeout=self.timeout) as response:
                http_status = getattr(response, "status", None)
                if http_status is None:
                    http_status = response.getcode()
                response_data = _read_json(response)
        except HTTPError as exc:
            response_data = _read_json(exc)
            if _is_invalid_subscription_error(response_data):
                self._deactivate(subscriptions)
                return _failure("invalid_subscription", "invalid_subscription", "OneSignal rejected the browser subscription.")
            return _http_failure(exc.code, response_data)
        except (socket.timeout, TimeoutError):
            return _failure("timeout", "timeout", "OneSignal request timed out.")
        except URLError as exc:
            if isinstance(getattr(exc, "reason", None), (socket.timeout, TimeoutError)):
                return _failure("timeout", "timeout", "OneSignal request timed out.")
            return _failure("connection_error", "connection_error", "Could not connect to OneSignal.")
        except (OSError, ValueError):
            return _failure("connection_error", "connection_error", "Could not connect to OneSignal.")

        if not isinstance(http_status, int) or not 200 <= http_status < 300:
            if _is_invalid_subscription_error(response_data):
                self._deactivate(subscriptions)
                return _failure("invalid_subscription", "invalid_subscription", "OneSignal rejected the browser subscription.")
            return _http_failure(http_status, response_data)

        message_id = response_data.get("id") if isinstance(response_data, dict) else None
        recipients = response_data.get("recipients") if isinstance(response_data, dict) else None
        if not isinstance(message_id, str) or not message_id.strip() or self.rest_api_key in message_id:
            self._deactivate(subscriptions)
            return _failure(
                "invalid_subscription",
                "invalid_subscription",
                "OneSignal did not create a message for an active browser subscription.",
            )
        if isinstance(recipients, int) and not isinstance(recipients, bool) and recipients == 0:
            self._deactivate(subscriptions)
            return _failure(
                "invalid_subscription",
                "invalid_subscription",
                "OneSignal found no active browser subscription for this user.",
                provider_message_id=message_id,
            )

        provider_response = {"http_status": http_status}
        if isinstance(recipients, int) and not isinstance(recipients, bool) and recipients >= 0:
            provider_response["recipients"] = recipients
        return ProviderResult(
            status=NotificationLog.Status.ACCEPTED,
            provider_status="accepted",
            provider_message_id=message_id,
            provider_response=provider_response,
        )

    @staticmethod
    def _deactivate(subscriptions):
        PushSubscription.objects.filter(pk__in=[subscription.pk for subscription in subscriptions]).update(is_active=False)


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


def _error_text(data):
    if not isinstance(data, dict):
        return ""
    values = [data.get("errors"), data.get("error"), data.get("message")]
    return " ".join(str(value)[:2048] for value in values if value is not None).lower()


def _is_invalid_subscription_error(data):
    error_text = _error_text(data)
    return any(fragment in error_text for fragment in INVALID_SUBSCRIPTION_TEXT)


def _http_failure(http_status, data):
    metadata = {"http_status": http_status} if isinstance(http_status, int) else {}
    provider_code = data.get("code") if isinstance(data, dict) else None
    if isinstance(provider_code, str) and SAFE_CODE_PATTERN.fullmatch(provider_code):
        metadata["provider_error_code"] = provider_code
    elif isinstance(provider_code, int):
        metadata["provider_error_code"] = provider_code
    if http_status in {401, 403}:
        return _failure("authentication_failed", "authentication_error", "OneSignal rejected its REST API credentials.", **metadata)
    if http_status == 429:
        return _failure("rate_limited", "rate_limited", "OneSignal rate limit was reached.", **metadata)
    if isinstance(http_status, int) and http_status >= 500:
        return _failure("provider_unavailable", "provider_error", "OneSignal is temporarily unavailable.", **metadata)
    return _failure("provider_rejected", "provider_error", "OneSignal rejected the Web Push request.", **metadata)


def _failure(code, provider_status, message, *, status=NotificationLog.Status.FAILED, **metadata):
    return ProviderResult(
        status=status,
        provider_status=provider_status,
        error_details={"code": code, "message": message, **metadata},
    )
