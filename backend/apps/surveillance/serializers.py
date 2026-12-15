from __future__ import annotations

from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from rest_framework import serializers

from apps.surveillance.models import Camera, ProtectedAsset, RestrictedZone, SystemConfig


class CameraSerializer(serializers.ModelSerializer):
    class Meta:
        model = Camera
        fields = [
            "id",
            "camera_name",
            "camera_type",
            "stream_url",
            "connection_status",
            "enabled",
            "location",
            "configuration",
            "created_at",
        ]
        extra_kwargs = {
            "stream_url": {"write_only": True, "required": False},
        }


class RestrictedZoneSerializer(serializers.ModelSerializer):
    class Meta:
        model = RestrictedZone
        fields = ["id", "zone_name", "camera", "polygon_coordinates", "dwell_threshold", "enabled", "created_at"]

    def validate_polygon_coordinates(self, value):
        if not isinstance(value, list) or len(value) < 3:
            raise serializers.ValidationError("Polygon must have at least 3 [x, y] points.")
        for pt in value:
            if not isinstance(pt, (list, tuple)) or len(pt) != 2:
                raise serializers.ValidationError("Each point must be [x, y].")
            if not (0.0 <= float(pt[0]) <= 1.0 and 0.0 <= float(pt[1]) <= 1.0):
                raise serializers.ValidationError("Coordinates must be normalized between 0.0 and 1.0.")
        return value


class SystemConfigSerializer(serializers.ModelSerializer):
    effective_armed = serializers.SerializerMethodField()

    class Meta:
        model = SystemConfig
        fields = [
            "id",
            "armed_status",
            "effective_armed",
            "night_schedule_enabled",
            "schedule_start",
            "schedule_end",
            "timezone",
            "siren_enabled",
            "telegram_enabled",
            "risk_threshold",
            "notification_cooldown",
            "evidence_retention_days",
            "updated_at",
        ]

    def get_effective_armed(self, obj: SystemConfig) -> bool:
        return obj.is_currently_armed()

    def validate_timezone(self, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise serializers.ValidationError(f"Unknown timezone '{value}'.") from exc
        return value


class ProtectedAssetSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProtectedAsset
        fields = ["id", "asset_name", "camera", "object_class", "anchor_coordinates", "enabled", "last_seen", "status"]
