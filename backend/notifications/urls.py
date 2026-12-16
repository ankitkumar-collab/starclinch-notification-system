from rest_framework.routers import DefaultRouter

from notifications.views import NotificationTemplateAdminViewSet


router = DefaultRouter()
router.register("", NotificationTemplateAdminViewSet, basename="admin-template")

urlpatterns = router.urls
