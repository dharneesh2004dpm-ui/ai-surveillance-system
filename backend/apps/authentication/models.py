from __future__ import annotations

from django.conf import settings
from django.db import models


class UserRole(models.TextChoices):
    ADMIN = "admin", "Admin"
    OPERATOR = "operator", "Operator"
    VIEWER = "viewer", "Viewer"


class UserProfile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="profile")
    role = models.CharField(max_length=20, choices=UserRole.choices, default=UserRole.VIEWER)

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"


def get_user_role(user) -> str:
    if not user or not user.is_authenticated:
        return ""
    if getattr(user, "is_engine_service", False):
        return "engine"
    if getattr(user, "is_superuser", False):
        return UserRole.ADMIN
    profile = getattr(user, "profile", None)
    return profile.role if profile is not None else UserRole.VIEWER
