"""WhatsApp Cloud API template-message service."""

import json
import os
import re
import socket
from collections.abc import Mapping
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from django.core.exceptions import ValidationError

from notifications.models import NotificationChannel, NotificationLog
from notifications.providers import ProviderResult
from notifications.validators import validate_whatsapp_template


GRAPH_API_VERSION = "v27.0"
GRAPH_API_ROOT = "https://graph.facebook.com"
REQUEST_TIMEOUT_SECONDS = 10
MAX_RESPONSE_BYTES = 65_536
PHONE_PATTERN = re.compile(r"^\+?[1-9][0-9]{7,14}$")
TEMPLATE_NAME_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,511}$")
LANGUAGE_PATTERN = re.compile(r"^[a-z]{2,3}(?:_[A-Z]{2,4})?$")
PLACEHOLDER_PATTERN = re.compile(r"\{\{([1-9][0-9]{0,2})\}\}")
RATE_LIMIT_CODES = {4, 17, 32, 613, 80007}


class WhatsAppCloudAPIService:
    """Send approved text templates with Meta's versioned Cloud API endpoint."""

    def __init__(self, access_token, phone_number_id, *, timeout=REQUEST_TIMEOUT_SECONDS, http_open=urlopen):
        self.access_token = access_token
        self.phone_number_id = phone_number_id
        self.timeout = timeout
        self.http_open = http_open

    @classmethod
    def from_environment(cls):
        return cls(
            os.environ.get("WHATSAPP_ACCESS_TOKEN", "").strip(),
            os.environ.get("PHONE_NUMBER_ID", "").strip(),
        )

    @property
    def is_configured(self):
        return bool(
            self.access_token
            and not any(character.isspace() for character in self.access_token)
            and len(self.access_token) <= 4096
            and isinstance(self.phone_number_id, str)
            and re.fullmatch(r"[0-9]{1,64}", self.phone_number_id)
        )

    def send(self, *, template, message, recipient_context, user=None):
        """Attempt one template send and return safe, normalized provider metadata."""
        if not self.is_configured:
            return _failure(
                "provider_not_configured",
                "provider_not_configured",
                "WhatsApp Cloud API credentials are not configured. No message was sent.",
                status=NotificationLog.Status.NOT_CONFIGURED,
            )

        recipient = _recipient_number(recipient_context)
        if recipient is None:
            return _failure("invalid_recipient", "invalid_recipient", "A valid WhatsApp recipient phone number is required.")

        if getattr(template, "channel", None) != NotificationChannel.WHATSAPP:
            return _failure("invalid_template", "invalid_template", "A WhatsApp template is required.")
        if getattr(message, "channel", None) != NotificationChannel.WHATSAPP:
            return _failure("invalid_message", "invalid_message", "A rendered WhatsApp message is required.")

        data = getattr(message, "whatsapp_template", None)
        variables = getattr(message, "variables", None)
        if data != getattr(template, "whatsapp_template", None):
            return _failure("invalid_template_data", "invalid_request", "Rendered WhatsApp template does not match its configuration.")
        try:
            validate_whatsapp_template(data)
            payload = _build_payload(data, variables, recipient)
        except (TypeError, ValueError, ValidationError):
            return _failure(
                "invalid_template_data",
                "invalid_request",
                "The approved WhatsApp template or its rendered parameters are invalid or unsupported.",
            )

        url = f"{GRAPH_API_ROOT}/{GRAPH_API_VERSION}/{self.phone_number_id}/messages"
        request = Request(
            url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.access_token}",
                "Content-Type": "application/json",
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
            # Read only for structured error codes. Never return/store the raw provider body.
            response_data = _read_json(exc)
            return _http_failure(exc.code, response_data)
        except (socket.timeout, TimeoutError):
            return _failure("timeout", "timeout", "WhatsApp Cloud API request timed out.")
        except URLError as exc:
            if isinstance(getattr(exc, "reason", None), (socket.timeout, TimeoutError)):
                return _failure("timeout", "timeout", "WhatsApp Cloud API request timed out.")
            return _failure("connection_error", "connection_error", "Could not connect to WhatsApp Cloud API.")
        except (OSError, ValueError):
            return _failure("connection_error", "connection_error", "Could not connect to WhatsApp Cloud API.")

        if not (200 <= http_status < 300):
            return _http_failure(http_status, response_data)

        messages = response_data.get("messages") if isinstance(response_data, dict) else None
        message_data = messages[0] if isinstance(messages, list) and messages else None
        message_id = message_data.get("id") if isinstance(message_data, dict) else None
        if not isinstance(message_id, str) or not message_id.strip():
            return _failure(
                "invalid_provider_response",
                "invalid_response",
                "WhatsApp Cloud API returned an unexpected response. The delivery state is unknown.",
            )
        if self.access_token in message_id:
            return _failure(
                "invalid_provider_response",
                "invalid_response",
                "WhatsApp Cloud API returned an unexpected response. The delivery state is unknown.",
            )

        provider_status = message_data.get("message_status", "accepted")
        if not isinstance(provider_status, str) or not re.fullmatch(r"[A-Za-z0-9_.-]{1,64}", provider_status):
            provider_status = "accepted"
        return ProviderResult(
            status=NotificationLog.Status.ACCEPTED,
            provider_status=provider_status,
            provider_message_id=message_id,
            provider_response={"http_status": http_status, "message_status": provider_status},
        )


def _recipient_number(recipient_context):
    if not isinstance(recipient_context, Mapping):
        return None
    value = recipient_context.get("phone")
    if not isinstance(value, str):
        return None
    # Permit common human formatting, then require international country-code form.
    normalized = re.sub(r"[\s().-]", "", value)
    if not PHONE_PATTERN.fullmatch(normalized):
        return None
    return normalized.lstrip("+")


def _build_payload(template_data, variables, recipient):
    if not isinstance(template_data, dict) or not isinstance(variables, dict):
        raise ValueError("Template data and variables must be objects.")
    if len(variables) > 50 or any(
        not isinstance(key, str)
        or not re.fullmatch(r"[1-9][0-9]{0,2}", key)
        or not isinstance(value, str)
        or not value
        or len(value) > 1024
        for key, value in variables.items()
    ):
        raise ValueError("Template parameters must be bounded strings keyed by positive positions.")

    name = template_data.get("name")
    language = template_data.get("language")
    if not isinstance(name, str) or not TEMPLATE_NAME_PATTERN.fullmatch(name):
        raise ValueError("Invalid approved template name.")
    if not isinstance(language, str) or not LANGUAGE_PATTERN.fullmatch(language):
        raise ValueError("Invalid template language.")
    if template_data.get("status") != "APPROVED":
        raise ValueError("Only approved templates can be sent.")
    components = template_data.get("components")
    if not isinstance(components, list) or not components:
        raise ValueError("Template components are required.")

    request_components = []
    for component in components:
        if not isinstance(component, dict):
            raise ValueError("Template component must be an object.")
        component_type = component.get("type")
        if component_type in {"BODY", "HEADER"}:
            if component_type == "HEADER" and component.get("format", "TEXT") != "TEXT":
                raise ValueError("Only text headers are supported by this service.")
            text = component.get("text", "")
            if not isinstance(text, str):
                raise ValueError("Template component text must be a string.")
            parameters = _text_parameters(text, variables)
            if parameters:
                request_components.append({"type": component_type.lower(), "parameters": parameters})
        elif component_type == "BUTTONS":
            buttons = component.get("buttons", [])
            if not isinstance(buttons, list):
                raise ValueError("Template buttons must be a list.")
            for index, button in enumerate(buttons):
                if not isinstance(button, dict):
                    raise ValueError("Template button must be an object.")
                url = button.get("url", "")
                if not isinstance(url, str):
                    raise ValueError("Template button URL must be a string.")
                placeholders = PLACEHOLDER_PATTERN.findall(url)
                if placeholders:
                    if button.get("type") != "URL" or len(placeholders) != 1:
                        raise ValueError("Only one dynamic URL parameter per URL button is supported.")
                    value = variables.get(placeholders[0])
                    if not isinstance(value, str) or not value:
                        raise ValueError("A URL button parameter is missing.")
                    request_components.append(
                        {
                            "type": "button",
                            "sub_type": "url",
                            "index": str(index),
                            "parameters": [{"type": "text", "text": value}],
                        }
                    )
        elif component_type != "FOOTER":
            # Media headers and other interactive template types require distinct
            # parameter shapes; fail closed rather than sending a malformed payload.
            raise ValueError("Unsupported approved template component type.")

    return {
        "messaging_product": "whatsapp",
        "recipient_type": "individual",
        "to": recipient,
        "type": "template",
        "template": {
            "name": name,
            "language": {"code": language},
            **({"components": request_components} if request_components else {}),
        },
    }


def _text_parameters(text, variables):
    positions = PLACEHOLDER_PATTERN.findall(text)
    if not positions:
        return []
    if any(not isinstance(variables.get(position), str) or not variables[position] for position in positions):
        raise ValueError("A template parameter is missing.")
    return [{"type": "text", "text": variables[position]} for position in positions]


def _read_json(response):
    try:
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    except (AttributeError, OSError):
        return {}
    if len(raw) > MAX_RESPONSE_BYTES:
        return {}
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return {}
    return value if isinstance(value, dict) else {}


def _http_failure(http_status, response_data):
    error = response_data.get("error") if isinstance(response_data, dict) else None
    error = error if isinstance(error, dict) else {}
    code = error.get("code")
    try:
        code = int(code)
    except (TypeError, ValueError):
        code = None

    if http_status == 401 or code == 190:
        return _failure(
            "authentication_failed",
            "authentication_error",
            "WhatsApp Cloud API rejected authentication. Check that the access token is valid and not expired.",
            http_status=http_status,
        )
    if http_status == 429 or code in RATE_LIMIT_CODES:
        return _failure(
            "rate_limited",
            "rate_limited",
            "WhatsApp Cloud API rate limit was reached. Retry later.",
            http_status=http_status,
            provider_error_code=code,
        )
    return _failure(
        "provider_http_error",
        "http_error",
        "WhatsApp Cloud API rejected the request.",
        http_status=http_status,
        provider_error_code=code,
    )


def _failure(code, provider_status, message, *, status=NotificationLog.Status.FAILED, **metadata):
    return ProviderResult(
        status=status,
        provider_status=provider_status,
        error_details={"code": code, "message": message, **metadata},
    )
