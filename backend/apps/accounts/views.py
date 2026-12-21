"""Auth endpoints (Phase 4.1).

    POST /api/v1/auth/register/        create an account
    POST /api/v1/auth/token/           email + password → access + refresh
    POST /api/v1/auth/token/refresh/   refresh → new access + NEW refresh
    POST /api/v1/auth/logout/          blacklist a refresh token
    GET|PATCH /api/v1/me/              the logged-in user

Browser clients don't call these directly: the Next.js server does, and keeps
the tokens in httpOnly cookies (PLAN.md §6, BFF). Django is a plain
bearer-token API, usable by any client.
"""

from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework_simplejwt.views import (
    TokenBlacklistView,
    TokenObtainPairView,
    TokenRefreshView,
)

from apps.core.schema import error

from .serializers import MeSerializer, RegisterSerializer


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [AllowAny]  # opting out of the global IsAuthenticated
    authentication_classes = []  # a stale/garbage token mustn't block sign-up
    throttle_scope = "auth"


# The simplejwt views, with our throttle. They already skip authentication
# and permissions: the credentials are in the body.
class LoginView(TokenObtainPairView):
    throttle_scope = "auth"


class RefreshView(TokenRefreshView):
    throttle_scope = "auth"


class LogoutView(TokenBlacklistView):
    """Blacklists the refresh token. The access token can't be revoked: it
    stays valid until it expires (15 min), which is why it's short-lived."""

    throttle_scope = "auth"

    @extend_schema(responses={204: None, 401: error("Invalid or expired token.")})
    def post(self, request, *args, **kwargs):
        super().post(request, *args, **kwargs)  # raises 401 for a bad token
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = MeSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user
