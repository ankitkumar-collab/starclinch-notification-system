from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect, ensure_csrf_cookie, get_token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.serializers import LoginSerializer, LogoutSerializer, UserProfileSerializer
from notifications.events import dispatch_user_event
from push.models import PushSubscription


def csrf_protected(view):
    """Wrap a DRF view in real Django CSRF middleware (including for anonymous login)."""
    @csrf_protect
    def protected_view(request, *args, **kwargs):
        return view(request, *args, **kwargs)

    return protected_view


def no_store(response):
    response["Cache-Control"] = "no-store"
    response["Pragma"] = "no-cache"
    return response


@ensure_csrf_cookie
def csrf_bootstrap(request):
    """Set the CSRF cookie and return its masked token for the React client."""
    return no_store(JsonResponse({"status": "ready", "csrfToken": get_token(request)}))


def csrf_failure(request, reason=""):
    response = JsonResponse(
        {"error": {"code": "csrf_failed", "message": "CSRF verification failed. Refresh the page and try again."}},
        status=403,
    )
    return no_store(response)


class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    def post(self, request):
        serializer = LoginSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data["user"]
        django_login(request._request, user)
        dispatch_user_event("login", user)
        response = Response({"user": UserProfileSerializer(user).data})
        return no_store(response)


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        response = Response({"user": UserProfileSerializer(request.user).data})
        return no_store(response)


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        dispatch_user_event("logout", user)
        subscription_id = serializer.validated_data.get("subscription_id")
        if subscription_id:
            PushSubscription.objects.filter(
                user=user,
                onesignal_subscription_id=subscription_id,
                is_active=True,
            ).update(is_active=False)
        django_logout(request._request)
        response = Response({"status": "logged_out"})
        return no_store(response)
