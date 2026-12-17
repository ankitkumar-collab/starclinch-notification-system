from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from push.models import PushSubscription
from push.serializers import PushSubscriptionSerializer


class PushSubscriptionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = PushSubscriptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        PushSubscription.objects.update_or_create(
            onesignal_subscription_id=serializer.validated_data["subscription_id"],
            defaults={"user": request.user, "is_active": True},
        )
        return Response({"status": "subscribed"}, status=status.HTTP_200_OK)

    def delete(self, request):
        serializer = PushSubscriptionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        updated = PushSubscription.objects.filter(
            user=request.user,
            onesignal_subscription_id=serializer.validated_data["subscription_id"],
            is_active=True,
        ).update(is_active=False)
        if not updated:
            return Response(
                {"error": {"code": "subscription_not_found", "message": "This browser subscription is not active for your account."}},
                status=status.HTTP_404_NOT_FOUND,
            )
        return Response({"status": "unsubscribed"}, status=status.HTTP_200_OK)
