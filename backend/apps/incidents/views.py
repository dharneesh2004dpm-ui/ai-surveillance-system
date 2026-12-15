from __future__ import annotations

from rest_framework import filters, viewsets
from django_filters.rest_framework import DjangoFilterBackend

from apps.authentication.permissions import IsEngineOrOperatorOrAdmin
from apps.incidents.filters import IncidentAlertFilter
from apps.incidents.models import IncidentAlert
from apps.incidents.serializers import IncidentAlertSerializer


class IncidentAlertViewSet(viewsets.ModelViewSet):
    queryset = IncidentAlert.objects.select_related("camera").all()
    serializer_class = IncidentAlertSerializer
    permission_classes = [IsEngineOrOperatorOrAdmin]
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_class = IncidentAlertFilter
    search_fields = ["threat_type", "description", "ai_summary", "camera__camera_name"]
    ordering_fields = ["timestamp", "risk_score", "created_at"]
