from __future__ import annotations

import hmac
from django.conf import settings
from rest_framework import authentication, exceptions


class EngineServicePrincipal:
    """Authenticated principal representing the trusted local vision engine."""

    username = "vision_engine"
    is_authenticated = True
    is_active = True
    is_superuser = False
    is_engine_service = True


class EngineServiceTokenAuthentication(authentication.BaseAuthentication):
    """Authenticates vision_engine requests via X-Engine-Token header."""

    header_name = "HTTP_X_ENGINE_TOKEN"

    def authenticate(self, request):
        token = request.META.get(self.header_name)
        if not token:
            return None
        expected = getattr(settings, "ENGINE_SERVICE_TOKEN", "")
        if not expected or not hmac.compare_digest(token, expected):
            raise exceptions.AuthenticationFailed("Invalid engine service token.")
        return (EngineServicePrincipal(), None)
