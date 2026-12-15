from __future__ import annotations

from datetime import datetime, time, timezone
from io import BytesIO
from PIL import Image
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from rest_framework import status
from rest_framework.test import APITestCase

from apps.authentication.models import UserProfile, UserRole
from apps.incidents.models import IncidentAlert
from apps.surveillance.models import Camera, SystemConfig

User = get_user_model()


def _make_test_jpeg() -> SimpleUploadedFile:
    buf = BytesIO()
    Image.new("RGB", (32, 32), color=(200, 50, 50)).save(buf, format="JPEG")
    buf.seek(0)
    return SimpleUploadedFile("snap.jpg", buf.read(), content_type="image/jpeg")


class BackendPhase4Tests(APITestCase):
    def setUp(self) -> None:
        self.admin = User.objects.create_user(username="admin1", password="Password123!")
        UserProfile.objects.create(user=self.admin, role=UserRole.ADMIN)

        self.viewer = User.objects.create_user(username="viewer1", password="Password123!")
        UserProfile.objects.create(user=self.viewer, role=UserRole.VIEWER)

        self.camera = Camera.objects.create(camera_name="Front Door", camera_type="webcam", stream_url="0")

    def _auth_as(self, username: str) -> None:
        resp = self.client.post("/api/auth/login/", {"username": username, "password": "Password123!"})
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {resp.data['access']}")

    def test_viewer_cannot_arm_disarm_but_admin_can(self) -> None:
        self._auth_as("viewer1")
        r_forbid = self.client.patch("/api/config/", {"armed_status": "Disarmed"}, format="json")
        self.assertEqual(r_forbid.status_code, status.HTTP_403_FORBIDDEN)

        self._auth_as("admin1")
        r_ok = self.client.patch("/api/config/", {"armed_status": "Disarmed"}, format="json")
        self.assertEqual(r_ok.status_code, status.HTTP_200_OK)
        self.assertEqual(r_ok.data["armed_status"], "Disarmed")

    @override_settings(ENGINE_SERVICE_TOKEN="test-engine-token")
    def test_engine_posts_incident_with_image_and_filters_work(self) -> None:
        self.client.credentials(HTTP_X_ENGINE_TOKEN="test-engine-token")
        resp = self.client.post(
            "/api/alerts/",
            {
                "external_event_id": "inc_12345",
                "camera": self.camera.id,
                "threat_type": "Restricted Zone Loitering Candidate",
                "timestamp": "2026-12-15T12:00:00Z",
                "confidence": 0.88,
                "risk_score": 65,
                "description": "Person stayed 8s",
                "image": _make_test_jpeg(),
            },
            format="multipart",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)

        self._auth_as("viewer1")
        list_resp = self.client.get("/api/alerts/?risk_level=high&search=stayed")
        self.assertEqual(list_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(list_resp.data["count"], 1)

    def test_invalid_image_extension_rejected(self) -> None:
        self._auth_as("admin1")
        bad_file = SimpleUploadedFile("malware.exe", b"MZ", content_type="application/octet-stream")
        resp = self.client.post(
            "/api/alerts/",
            {
                "camera": self.camera.id,
                "threat_type": "Test",
                "timestamp": "2026-12-15T12:00:00Z",
                "risk_score": 40,
                "image": bad_file,
            },
            format="multipart",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_midnight_crossing_schedule_logic(self) -> None:
        cfg = SystemConfig(
            armed_status=SystemConfig.ArmedStatus.SCHEDULED,
            night_schedule_enabled=True,
            schedule_start=time(23, 0),
            schedule_end=time(5, 0),
            timezone="UTC",
        )
        self.assertTrue(cfg.is_currently_armed(datetime(2026, 12, 15, 23, 30, tzinfo=timezone.utc)))
        self.assertTrue(cfg.is_currently_armed(datetime(2026, 12, 16, 2, 15, tzinfo=timezone.utc)))
        self.assertFalse(cfg.is_currently_armed(datetime(2026, 12, 15, 14, 0, tzinfo=timezone.utc)))
