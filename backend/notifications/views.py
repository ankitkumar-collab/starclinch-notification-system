from rest_framework import status
from rest_framework.decorators import action
from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.viewsets import GenericViewSet
from rest_framework.mixins import CreateModelMixin, ListModelMixin, RetrieveModelMixin, UpdateModelMixin

from notifications.models import NotificationTemplate
from notifications.serializers import NotificationTemplateSerializer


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
        return Response(
            {
                "error": {
                    "code": "provider_not_configured",
                    "message": f"{template.get_channel_display()} test sending is not configured. No message was sent.",
                }
            },
            status=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
