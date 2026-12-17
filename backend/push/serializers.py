from rest_framework import serializers


class PushSubscriptionSerializer(serializers.Serializer):
    subscription_id = serializers.UUIDField()

