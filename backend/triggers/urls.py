from rest_framework.routers import DefaultRouter

from triggers.views import TriggerAdminViewSet


router = DefaultRouter()
router.register("", TriggerAdminViewSet, basename="admin-trigger")

urlpatterns = router.urls
