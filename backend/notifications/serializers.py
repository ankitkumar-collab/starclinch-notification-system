from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from notifications.models import NotificationTemplate


class NotificationTemplateSerializer(serializers.ModelSerializer):
    class Meta:
        model = NotificationTemplate
        fields = (
            "id",
            "trigger",
            "channel",
            "title",
            "subject",
            "body",
            "variable_mappings",
            "whatsapp_template",
            "is_enabled",
            "created_at",
            "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def validate(self, attrs):
        instance = self.instance or NotificationTemplate()
        for field, value in attrs.items():
            setattr(instance, field, value)
        try:
            instance.full_clean()
        except DjangoValidationError as exc:
            raise serializers.ValidationError(getattr(exc, "message_dict", exc.messages)) from exc
        return attrs


class WhatsAppTestSendSerializer(serializers.Serializer):
    phone = serializers.CharField(max_length=32)
    recipient_context = serializers.JSONField(required=False, default=dict)
    event_context = serializers.JSONField(required=False, default=dict)

    def validate_phone(self, value):
        import re

        normalized = re.sub(r"[\s().-]", "", value)
        if not re.fullmatch(r"\+?[1-9][0-9]{7,14}", normalized):
            raise serializers.ValidationError("Enter a valid international phone number with country code.")
        return normalized

    def validate_recipient_context(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Recipient context must be a JSON object.")
        return value

    def validate_event_context(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Event context must be a JSON object.")
        return value


class EmailTestSendSerializer(serializers.Serializer):
    email = serializers.EmailField(max_length=254)
    recipient_context = serializers.JSONField(required=False, default=dict)
    event_context = serializers.JSONField(required=False, default=dict)

    def validate_recipient_context(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Recipient context must be a JSON object.")
        return value

    def validate_event_context(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Event context must be a JSON object.")
        return value


class WebPushTestSendSerializer(serializers.Serializer):
    recipient_context = serializers.JSONField(required=False, default=dict)
    event_context = serializers.JSONField(required=False, default=dict)

    def validate_recipient_context(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Recipient context must be a JSON object.")
        return value

    def validate_event_context(self, value):
        if not isinstance(value, dict):
            raise serializers.ValidationError("Event context must be a JSON object.")
        return value
