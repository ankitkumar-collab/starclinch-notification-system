"""Provider service contract. Provider-specific HTTP clients live outside dispatch."""

from dataclasses import dataclass, field
from typing import Mapping, Protocol

from notifications.models import NotificationLog


@dataclass(frozen=True)
class ProviderResult:
    status: str
    provider_status: str = ""
    provider_message_id: str = ""
    provider_response: Mapping = field(default_factory=dict)
    error_details: Mapping | str = field(default_factory=dict)


class ProviderService(Protocol):
    def send(self, *, template, message, recipient_context, user=None) -> ProviderResult:
        """Attempt delivery and return metadata; implementations own provider I/O."""


class NotConfiguredProvider:
    def send(self, *, template, message, recipient_context, user=None):
        return ProviderResult(
            status=NotificationLog.Status.NOT_CONFIGURED,
            provider_status="not_configured",
            error_details={
                "code": "provider_not_configured",
                "message": "No provider service is configured. No message was sent.",
            },
        )


def get_provider_service(channel):
    """Resolve a channel service without coupling dispatch to provider HTTP clients."""
    if channel == "whatsapp":
        from notifications.whatsapp import WhatsAppCloudAPIService

        service = WhatsAppCloudAPIService.from_environment()
        if service.is_configured:
            return service
    elif channel == "email":
        from notifications.transactional_email import TransactionalEmailService

        service = TransactionalEmailService.from_environment()
        if service.is_configured:
            return service
    elif channel == "web_push":
        from notifications.onesignal_push import OneSignalWebPushService

        service = OneSignalWebPushService.from_environment()
        if service.is_configured:
            return service
    return NotConfiguredProvider()
