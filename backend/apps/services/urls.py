from rest_framework.routers import SimpleRouter

from .views import ServiceViewSet

# Mounted under /api/v1/orgs/<slug:org_slug>/services/ (see config/urls.py).
# The router generates the same two URLs we wrote by hand in Step 3.1:
#   ""            name="service-list"    GET → list,     POST → create
#   "<uuid:pk>/"  name="service-detail"  GET → retrieve, PATCH → partial_update,
#                                        DELETE → destroy
# use_regex_path=False: Django path() syntax, so the viewset's
# lookup_value_converter ("uuid") is used.
router = SimpleRouter(use_regex_path=False)
router.register("", ServiceViewSet, basename="service")

urlpatterns = router.urls
