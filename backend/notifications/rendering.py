"""Safe template rendering for named variables and approved WhatsApp positions."""

import copy
import re
from collections.abc import Mapping
from dataclasses import dataclass

from django.core.exceptions import ValidationError as DjangoValidationError

from notifications.models import NotificationChannel


PLACEHOLDER_PATTERN = re.compile(r"\{\{([A-Za-z][A-Za-z0-9_]*|[1-9][0-9]{0,2})\}\}")
MAX_CONTEXT_DEPTH = 8


class TemplateRenderError(Exception):
    """Raised when a configured variable cannot be resolved safely."""


@dataclass(frozen=True)
class RenderedMessage:
    channel: str
    title: str = ""
    subject: str = ""
    body: str = ""
    whatsapp_template: dict | None = None
    variables: dict | None = None


def _normalize_context(value, depth=0):
    if depth > MAX_CONTEXT_DEPTH:
        raise TemplateRenderError("Template context is too deeply nested.")
    if isinstance(value, Mapping):
        normalized = {}
        for key, item in value.items():
            if not isinstance(key, str):
                raise TemplateRenderError("Template context keys must be strings.")
            normalized[key] = _normalize_context(item, depth + 1)
        return normalized
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    raise TemplateRenderError("Template context contains an unsupported value.")


def _build_context(user, recipient_context, event_context):
    if not isinstance(recipient_context, Mapping) or not isinstance(event_context, Mapping):
        raise TemplateRenderError("Recipient and event contexts must be mappings.")

    user_context = {
        field: getattr(user, field, None)
        for field in ("id", "username", "first_name", "last_name", "email")
    }
    return {
        "user": _normalize_context(user_context),
        "recipient": _normalize_context(recipient_context),
        "event": _normalize_context(event_context),
    }


def _resolve_path(path, context):
    value = context
    for segment in path.split("."):
        if not isinstance(value, Mapping) or segment not in value:
            raise TemplateRenderError("A configured template variable is unavailable.")
        value = value[segment]
    if value is None or isinstance(value, (Mapping, list, tuple)):
        raise TemplateRenderError("A configured template variable is not a scalar value.")
    return str(value)


def _render_text(value, mappings, resolved):
    def replace(match):
        placeholder = match.group(1)
        if placeholder not in mappings:
            raise TemplateRenderError("A template placeholder has no configured mapping.")
        return resolved[placeholder]

    rendered = PLACEHOLDER_PATTERN.sub(replace, value)
    if "{{" in rendered or "}}" in rendered:
        raise TemplateRenderError("A template contains an unsupported placeholder.")
    return rendered


def render_template(template, *, user, recipient_context=None, event_context=None):
    """Resolve only explicit, validated mappings; never evaluate Python expressions."""
    if not getattr(user, "is_authenticated", False):
        raise TemplateRenderError("An authenticated user is required to render this notification.")

    try:
        template.full_clean()
    except DjangoValidationError as exc:
        raise TemplateRenderError("Notification template validation failed.") from exc

    context = _build_context(user, recipient_context or {}, event_context or {})
    mappings = template.variable_mappings
    resolved = {key: _resolve_path(path, context) for key, path in mappings.items()}

    if template.channel == NotificationChannel.WHATSAPP:
        return RenderedMessage(
            channel=template.channel,
            whatsapp_template=copy.deepcopy(template.whatsapp_template),
            variables=resolved,
        )

    return RenderedMessage(
        channel=template.channel,
        title=_render_text(template.title, mappings, resolved),
        subject=_render_text(template.subject, mappings, resolved),
        body=_render_text(template.body, mappings, resolved),
        variables=resolved,
    )
