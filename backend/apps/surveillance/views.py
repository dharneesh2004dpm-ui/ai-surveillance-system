from __future__ import annotations

from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.authentication.permissions import IsAdminForConfigWrite, IsOperatorOrAdminForWrite
from apps.surveillance.models import Camera, ProtectedAsset, RestrictedZone, SystemConfig
from apps.surveillance.serializers import (
    CameraSerializer,
    ProtectedAssetSerializer,
    RestrictedZoneSerializer,
    SystemConfigSerializer,
)


class CameraViewSet(viewsets.ModelViewSet):
    queryset = Camera.objects.all().order_by("id")
    serializer_class = CameraSerializer
    permission_classes = [IsOperatorOrAdminForWrite]

    @action(detail=False, methods=["post"], url_path="heartbeat")
    def heartbeat(self, request):
        cameras = request.data.get("cameras", {})
        updated = 0
        for cam_key, info in cameras.items():
            cam, _ = Camera.objects.get_or_create(
                id=int(cam_key) + 1 if str(cam_key).isdigit() else 1,
                defaults={"camera_name": info.get("name", f"Camera {cam_key}"), "camera_type": "webcam"},
            )
            cam.connection_status = info.get("status", Camera.ConnectionStatus.ONLINE)
            cam.configuration = {**cam.configuration, "capture_fps": info.get("capture_fps", 0)}
            cam.save(update_fields=["connection_status", "configuration"])
            updated += 1
        return Response({"updated": updated}, status=status.HTTP_200_OK)


class RestrictedZoneViewSet(viewsets.ModelViewSet):
    queryset = RestrictedZone.objects.select_related("camera").all().order_by("id")
    serializer_class = RestrictedZoneSerializer
    permission_classes = [IsOperatorOrAdminForWrite]
    filterset_fields = ["camera", "enabled"]


class ProtectedAssetViewSet(viewsets.ModelViewSet):
    queryset = ProtectedAsset.objects.select_related("camera").all().order_by("id")
    serializer_class = ProtectedAssetSerializer
    permission_classes = [IsOperatorOrAdminForWrite]


class SystemConfigView(APIView):
    permission_classes = [IsAdminForConfigWrite]

    def _get_singleton(self) -> SystemConfig:
        obj, _ = SystemConfig.objects.get_or_create(id=1)
        return obj

    def get(self, request):
        serializer = SystemConfigSerializer(self._get_singleton())
        return Response(serializer.data)

    def patch(self, request):
        obj = self._get_singleton()
        serializer = SystemConfigSerializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)
