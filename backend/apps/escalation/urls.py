from rest_framework.routers import SimpleRouter

from .views import EscalationPolicyViewSet

# Mounted under /api/v1/orgs/<slug:org_slug>/escalation-policies/
router = SimpleRouter(use_regex_path=False)
router.register("", EscalationPolicyViewSet, basename="escalation-policy")

urlpatterns = router.urls
