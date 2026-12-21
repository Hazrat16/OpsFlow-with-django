from rest_framework.routers import SimpleRouter

from .views import NotificationViewSet

# Mounted under /api/v1/orgs/<slug:org_slug>/notifications/
router = SimpleRouter(use_regex_path=False)
router.register("", NotificationViewSet, basename="notification")

urlpatterns = router.urls
