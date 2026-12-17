"""Central trigger dispatcher; channel providers are injected services."""

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from django.core.exceptions import PermissionDenied, ValidationError

from notifications.models import NotificationChannel, NotificationLog, NotificationTemplate
from notifications.providers import ProviderResult, get_provider_service
from notifications.rendering import TemplateRenderError, render_template
from notifications.sanitization import sanitize_provider_response, sanitize_provider_text
from triggers.models import Trigger


logger = logging.getLogger(__name__)
SAFE_STATUS_PATTERN = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")
CHANNEL_ORDER = (
    NotificationChannel.WHATSAPP,
    NotificationChannel.EMAIL,
    NotificationChannel.WEB_PUSH,
)


@dataclass
class DispatchReport:
    trigger: Trigger
    logs: list[NotificationLog] = field(default_factory=list)
    skipped_channels: dict[str, str] = field(default_factory=dict)


def _safe_object(value):
    if isinstance(value, Mapping):
        try:
            return sanitize_provider_response(dict(value))
        except (ValidationError, TypeError, ValueError):
            return {"code": "invalid_provider_metadata"}
    if isinstance(value, str):
        try:
            return sanitize_provider_response({"message": value})
        except (ValidationError, TypeError, ValueError):
            return {"code": "invalid_provider_metadata"}
    return {}


def _failure_result(code, provider_status):
    return ProviderResult(
        status=NotificationLog.Status.FAILED,
        provider_status=provider_status,
        error_details={"code": code, "message": "The notification channel attempt failed."},
    )


def _normalize_result(result):
    if not isinstance(result, ProviderResult):
        return _failure_result("invalid_provider_result", "invalid_result")

    allowed_statuses = set(NotificationLog.Status.values)
    status = (
        result.status
        if isinstance(result.status, str) and result.status in allowed_statuses
        else NotificationLog.Status.FAILED
    )
    provider_status = sanitize_provider_text(result.provider_status, max_length=64)
    if not SAFE_STATUS_PATTERN.fullmatch(provider_status):
        provider_status = "provider_status_redacted" if provider_status else ""

    return ProviderResult(
        status=status,
        provider_status=provider_status,
        provider_message_id=sanitize_provider_text(result.provider_message_id),
        provider_response=_safe_object(result.provider_response),
        error_details=_safe_object(result.error_details),
    )


def dispatch_trigger_event(
    trigger_key,
    *,
    user,
    recipient_context=None,
    event_context=None,
    provider_services=None,
):
    """Render and dispatch enabled templates independently for one authenticated user."""
    if not getattr(user, "is_authenticated", False):
        raise PermissionDenied("An authenticated user is required to dispatch notifications.")

    if recipient_context is None:
        recipient_context = {}
    if event_context is None:
        event_context = {}
    if not isinstance(recipient_context, Mapping) or not isinstance(event_context, Mapping):
        raise ValueError("Recipient and event contexts must be mappings.")

    trigger = Trigger.objects.get(key=trigger_key, is_active=True)
    configured = {
        template.channel: template
        for template in NotificationTemplate.objects.filter(trigger=trigger).order_by("channel")
    }
    report = DispatchReport(trigger=trigger)
    if provider_services is not None and not isinstance(provider_services, Mapping):
        raise ValueError("Provider services must be supplied as a channel mapping.")
    providers = provider_services or {}

    for channel in CHANNEL_ORDER:
        template = configured.get(channel)
        if template is None:
            report.skipped_channels[channel] = "missing_template"
            continue
        if not template.is_enabled:
            report.skipped_channels[channel] = "disabled"
            continue

        try:
            message = render_template(
                template,
                user=user,
                recipient_context=recipient_context,
                event_context=event_context,
            )
        except (TemplateRenderError, ValidationError):
            result = _failure_result("template_render_failed", "render_failed")
        else:
            try:
                provider = providers.get(channel) or get_provider_service(channel)
                result = provider.send(
                    template=template,
                    message=message,
                    recipient_context=recipient_context,
                    user=user,
                )
            except Exception:
                # Do not include exception text; provider exceptions can contain credentials or PII.
                logger.warning("Notification provider failed for trigger=%s channel=%s", trigger.key, channel)
                result = _failure_result("provider_error", "provider_error")

        safe_result = _normalize_result(result)
        log = NotificationLog.objects.create(
            trigger=trigger,
            template=template,
            user=user,
            channel=channel,
            status=safe_result.status,
            provider_status=safe_result.provider_status,
            provider_message_id=safe_result.provider_message_id,
            provider_response=dict(safe_result.provider_response),
            error_details=dict(safe_result.error_details),
        )
        report.logs.append(log)

    return report
