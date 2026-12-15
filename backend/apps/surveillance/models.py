from __future__ import annotations

from datetime import datetime, time, timezone
from zoneinfo import ZoneInfo
from django.db import models


class Camera(models.Model):
    class CameraType(models.TextChoices):
        WEBCAM = "webcam", "Webcam"
        HTTP = "http", "HTTP/MJPEG"
        RTSP = "rtsp", "RTSP"

    class ConnectionStatus(models.TextChoices):
        ONLINE = "online", "Online"
        RECONNECTING = "reconnecting", "Reconnecting"
        OFFLINE = "offline", "Offline"

    camera_name = models.CharField(max_length=120)
    camera_type = models.CharField(max_length=20, choices=CameraType.choices, default=CameraType.WEBCAM)
    stream_url = models.CharField(max_length=500, default="0")
    connection_status = models.CharField(
        max_length=20, choices=ConnectionStatus.choices, default=ConnectionStatus.OFFLINE
    )
    enabled = models.BooleanField(default=True)
    location = models.CharField(max_length=150, blank=True, default="")
    configuration = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.camera_name} ({self.connection_status})"


class RestrictedZone(models.Model):
    zone_name = models.CharField(max_length=120)
    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="zones")
    polygon_coordinates = models.JSONField(default=list)
    dwell_threshold = models.FloatField(default=5.0)
    enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return f"{self.zone_name} @ {self.camera.camera_name}"


class SystemConfig(models.Model):
    class ArmedStatus(models.TextChoices):
        ARMED = "Armed", "Armed"
        DISARMED = "Disarmed", "Disarmed"
        SCHEDULED = "Scheduled", "Scheduled"
        OFFLINE = "Offline", "Offline"

    armed_status = models.CharField(max_length=20, choices=ArmedStatus.choices, default=ArmedStatus.ARMED)
    night_schedule_enabled = models.BooleanField(default=False)
    schedule_start = models.TimeField(default=time(23, 0))
    schedule_end = models.TimeField(default=time(5, 0))
    timezone = models.CharField(max_length=64, default="Asia/Kolkata")
    siren_enabled = models.BooleanField(default=True)
    telegram_enabled = models.BooleanField(default=True)
    risk_threshold = models.IntegerField(default=40)
    notification_cooldown = models.IntegerField(default=30)
    evidence_retention_days = models.IntegerField(default=7)
    updated_at = models.DateTimeField(auto_now=True)

    def is_currently_armed(self, now_utc: datetime | None = None) -> bool:
        """Evaluate arm state, handling midnight-crossing night schedules in configured timezone."""
        if self.armed_status == self.ArmedStatus.ARMED:
            return True
        if self.armed_status in (self.ArmedStatus.DISARMED, self.ArmedStatus.OFFLINE):
            return False
        if not self.night_schedule_enabled:
            return False

        ref = now_utc or datetime.now(timezone.utc)
        local_time = ref.astimezone(ZoneInfo(self.timezone)).time()
        if self.schedule_start <= self.schedule_end:
            return self.schedule_start <= local_time <= self.schedule_end
        return local_time >= self.schedule_start or local_time <= self.schedule_end


class ProtectedAsset(models.Model):
    asset_name = models.CharField(max_length=120)
    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="assets")
    object_class = models.CharField(max_length=60)
    anchor_coordinates = models.JSONField(default=list)
    enabled = models.BooleanField(default=True)
    last_seen = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=40, default="Present")
