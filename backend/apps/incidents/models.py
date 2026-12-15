from __future__ import annotations

import uuid
from django.db import models
from apps.surveillance.models import Camera


class IncidentAlert(models.Model):
    class VerificationStatus(models.TextChoices):
        PENDING = "Pending", "Pending"
        VERIFIED = "Verified", "Verified"
        FALSE_ALARM = "False Alarm", "False Alarm"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    external_event_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    camera = models.ForeignKey(Camera, on_delete=models.CASCADE, related_name="incidents")
    threat_type = models.CharField(max_length=120)
    timestamp = models.DateTimeField()
    confidence = models.FloatField(default=0.0)
    risk_score = models.IntegerField(default=0)
    description = models.TextField(blank=True, default="")
    ai_summary = models.TextField(blank=True, default="")
    image = models.ImageField(upload_to="incidents/images/%Y/%m/%d/", null=True, blank=True)
    video_clip = models.FileField(upload_to="incidents/videos/%Y/%m/%d/", null=True, blank=True)
    verification_status = models.CharField(
        max_length=20, choices=VerificationStatus.choices, default=VerificationStatus.PENDING
    )
    contributing_signals = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-timestamp"]

    @property
    def risk_level(self) -> str:
        if self.risk_score >= 80:
            return "Critical"
        if self.risk_score >= 60:
            return "High"
        if self.risk_score >= 30:
            return "Medium"
        return "Low"
