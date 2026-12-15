from __future__ import annotations

import json
from pathlib import Path
from rest_framework import serializers

from apps.incidents.models import IncidentAlert
from apps.surveillance.models import Camera

MAX_IMAGE_BYTES = 10 * 1024 * 1024
MAX_VIDEO_BYTES = 100 * 1024 * 1024
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png"}
ALLOWED_VIDEO_EXTS = {".mp4"}


class IncidentAlertSerializer(serializers.ModelSerializer):
    camera_name = serializers.CharField(source="camera.camera_name", read_only=True)
    risk_level = serializers.CharField(read_only=True)
    image_url = serializers.SerializerMethodField()
    video_url = serializers.SerializerMethodField()
    camera = serializers.PrimaryKeyRelatedField(queryset=Camera.objects.all(), required=False)
    camera_key = serializers.CharField(write_only=True, required=False)

    class Meta:
        model = IncidentAlert
        fields = [
            "id",
            "external_event_id",
            "camera",
            "camera_key",
            "camera_name",
            "threat_type",
            "timestamp",
            "confidence",
            "risk_score",
            "risk_level",
            "description",
            "ai_summary",
            "image",
            "video_clip",
            "image_url",
            "video_url",
            "verification_status",
            "contributing_signals",
            "created_at",
        ]

    def get_image_url(self, obj: IncidentAlert) -> str | None:
        return f"/api/media/{obj.image.name}" if obj.image else None

    def get_video_url(self, obj: IncidentAlert) -> str | None:
        return f"/api/media/{obj.video_clip.name}" if obj.video_clip else None

    def validate_image(self, file):
        if file is None:
            return file
        ext = Path(file.name).suffix.lower()
        if ext not in ALLOWED_IMAGE_EXTS:
            raise serializers.ValidationError("Image must be .jpg, .jpeg, or .png.")
        if file.size > MAX_IMAGE_BYTES:
            raise serializers.ValidationError("Image exceeds 10 MB limit.")
        return file

    def validate_video_clip(self, file):
        if file is None:
            return file
        ext = Path(file.name).suffix.lower()
        if ext not in ALLOWED_VIDEO_EXTS:
            raise serializers.ValidationError("Video clip must be .mp4.")
        if file.size > MAX_VIDEO_BYTES:
            raise serializers.ValidationError("Video clip exceeds 100 MB limit.")
        return file

    def validate_contributing_signals(self, value):
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError as exc:
                raise serializers.ValidationError("Invalid JSON for contributing_signals.") from exc
        return value

    def create(self, validated_data):
        cam_key = validated_data.pop("camera_key", None)
        if "camera" not in validated_data:
            cam_id = int(cam_key) + 1 if cam_key and str(cam_key).isdigit() else 1
            cam, _ = Camera.objects.get_or_create(
                id=cam_id,
                defaults={"camera_name": f"Camera {cam_key or 0}", "camera_type": "webcam"},
            )
            validated_data["camera"] = cam
        return super().create(validated_data)
