from rest_framework import serializers, status
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet
from rest_framework.mixins import CreateModelMixin, ListModelMixin, RetrieveModelMixin, UpdateModelMixin

from notifications.dispatcher import _normalize_result
from notifications.models import NotificationChannel, NotificationLog, NotificationTemplate
from notifications.providers import NotConfiguredProvider, ProviderResult, get_provider_service
from notifications.rendering import TemplateRenderError, render_template
from notifications.serializers import (
    EmailTestSendSerializer,
    NotificationTemplateSerializer,
    WebPushTestSendSerializer,
    WhatsAppTestSendSerializer,
)


class NotificationTemplateAdminViewSet(
    ListModelMixin,
    RetrieveModelMixin,
    CreateModelMixin,
    UpdateModelMixin,
    GenericViewSet,
):
    queryset = NotificationTemplate.objects.select_related("trigger")
    serializer_class = NotificationTemplateSerializer
    permission_classes = [IsAdminUser]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    @action(detail=True, methods=["post"], permission_classes=[IsAdminUser], url_path="test-send")
    def test_send(self, request, pk=None):
        template = self.get_object()
        if template.channel == NotificationChannel.WHATSAPP:
            test_serializer_class = WhatsAppTestSendSerializer
            recipient_field = "phone"
        elif template.channel == NotificationChannel.EMAIL:
            test_serializer_class = EmailTestSendSerializer
            recipient_field = "email"
        elif template.channel == NotificationChannel.WEB_PUSH:
            test_serializer_class = WebPushTestSendSerializer
            recipient_field = None
        else:
            return Response(
                {
                    "error": {
                        "code": "provider_not_configured",
                        "message": f"{template.get_channel_display()} test sending is not configured. No message was sent.",
                    }
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        provider = get_provider_service(template.channel)
        if isinstance(provider, NotConfiguredProvider):
            provider_name = {
                NotificationChannel.WHATSAPP: "WhatsApp",
                NotificationChannel.EMAIL: "Email",
                NotificationChannel.WEB_PUSH: "OneSignal Web Push",
            }[template.channel]
            return Response(
                {"error": {"code": "provider_not_configured", "message": f"{provider_name} is not configured. No message was sent."}},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        serializer = test_serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        recipient_context = dict(serializer.validated_data["recipient_context"])
        if recipient_field:
            recipient_context[recipient_field] = serializer.validated_data[recipient_field]
        try:
            message = render_template(
                template,
                user=request.user,
                recipient_context=recipient_context,
                event_context=serializer.validated_data["event_context"],
            )
        except TemplateRenderError as exc:
            raise serializers.ValidationError({"test_context": str(exc)}) from exc

        try:
            result = provider.send(
                template=template,
                message=message,
                recipient_context=recipient_context,
                user=request.user,
            )
        except Exception:
            # Provider exceptions can contain credentials or recipient data.
            provider_name = {
                NotificationChannel.WHATSAPP: "WhatsApp",
                NotificationChannel.EMAIL: "Email",
                NotificationChannel.WEB_PUSH: "Web Push",
            }[template.channel]
            result = ProviderResult(
                status=NotificationLog.Status.FAILED,
                provider_status="provider_error",
                error_details={"code": "provider_error", "message": f"The {provider_name} test send failed."},
            )

        safe_result = _normalize_result(result)
        log = NotificationLog.objects.create(
            trigger=template.trigger,
            template=template,
            user=request.user,
            channel=template.channel,
            status=safe_result.status,
            provider_status=safe_result.provider_status,
            provider_message_id=safe_result.provider_message_id,
            provider_response=dict(safe_result.provider_response),
            error_details=dict(safe_result.error_details),
        )

        if log.status == NotificationLog.Status.ACCEPTED:
            provider_name = {
                NotificationChannel.WHATSAPP: "Meta",
                NotificationChannel.EMAIL: "Email provider",
                NotificationChannel.WEB_PUSH: "OneSignal",
            }[template.channel]
            return Response(
                {
                    "status": log.status,
                    "provider_message_id": log.provider_message_id,
                    "message": f"{provider_name} accepted the message for processing. Delivery is not confirmed.",
                },
                status=status.HTTP_202_ACCEPTED,
            )
        if log.status == NotificationLog.Status.NOT_CONFIGURED:
            provider_name = {
                NotificationChannel.WHATSAPP: "WhatsApp",
                NotificationChannel.EMAIL: "Email",
                NotificationChannel.WEB_PUSH: "OneSignal Web Push",
            }[template.channel]
            return Response(
                {"error": {"code": "provider_not_configured", "message": f"{provider_name} is not configured. No message was sent."}},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        if safe_result.error_details.get("code") in {"invalid_recipient", "unsubscribed", "invalid_subscription"}:
            return Response(
                {
                    "error": {
                        "code": safe_result.error_details["code"],
                        "message": safe_result.error_details.get("message", "No active browser subscription is available."),
                    }
                },
                status=status.HTTP_409_CONFLICT if template.channel == NotificationChannel.WEB_PUSH else status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            {
                "error": {
                    "code": safe_result.error_details.get("code", "provider_error"),
                    "message": safe_result.error_details.get("message", "Provider test send failed."),
                    "notification_log_id": log.pk,
                }
            },
            status=status.HTTP_502_BAD_GATEWAY,
        )
