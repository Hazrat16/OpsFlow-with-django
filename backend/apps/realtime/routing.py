from django.urls import path

from .consumers import OrgEventsConsumer

websocket_urlpatterns = [
    path("ws/orgs/<slug:org_slug>/", OrgEventsConsumer.as_asgi()),
]
