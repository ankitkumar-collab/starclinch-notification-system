from django.urls import path

from push.views import PushSubscriptionView


urlpatterns = [
    path("subscriptions/", PushSubscriptionView.as_view(), name="push-subscriptions"),
]
