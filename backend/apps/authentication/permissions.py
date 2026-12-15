from __future__ import annotations

from rest_framework.permissions import BasePermission, SAFE_METHODS

from apps.authentication.models import UserRole, get_user_role


class IsAdminForConfigWrite(BasePermission):
    """Any authenticated user (or engine) can read config; only admin can modify arm/disarm/config."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        return get_user_role(request.user) == UserRole.ADMIN


class IsOperatorOrAdminForWrite(BasePermission):
    """Viewers have read-only access; operators and admins can create/update."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        role = get_user_role(request.user)
        return role in (UserRole.ADMIN, UserRole.OPERATOR, "engine")


class IsEngineOrOperatorOrAdmin(BasePermission):
    """Allows engine service token to POST alerts/heartbeats; operators/admins to modify; viewers to read."""

    def has_permission(self, request, view) -> bool:
        if not request.user or not request.user.is_authenticated:
            return False
        if request.method in SAFE_METHODS:
            return True
        role = get_user_role(request.user)
        if getattr(request.user, "is_engine_service", False):
            return request.method == "POST"
        return role in (UserRole.ADMIN, UserRole.OPERATOR)
