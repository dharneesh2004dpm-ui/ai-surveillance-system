from __future__ import annotations

from datetime import timedelta
from django.db.models import Count, Q
from django.db.models.functions import TruncHour
from django.utils import timezone
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.incidents.models import IncidentAlert


class HourlyAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        since = timezone.now() - timedelta(hours=24)
        rows = (
            IncidentAlert.objects.filter(timestamp__gte=since)
            .annotate(hour=TruncHour("timestamp"))
            .values("hour")
            .annotate(count=Count("id"))
            .order_by("hour")
        )
        return Response([{"hour": r["hour"].isoformat(), "count": r["count"]} for r in rows])


class SummaryAnalyticsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        qs = IncidentAlert.objects.all()
        total = qs.count()
        high_risk = qs.filter(risk_score__gte=60).count()
        false_alarms = qs.filter(verification_status=IncidentAlert.VerificationStatus.FALSE_ALARM).count()
        verified = qs.filter(verification_status=IncidentAlert.VerificationStatus.VERIFIED).count()
        pending = qs.filter(verification_status=IncidentAlert.VerificationStatus.PENDING).count()

        by_category = list(qs.values("threat_type").annotate(count=Count("id")).order_by("-count"))
        by_camera = list(qs.values("camera__camera_name").annotate(count=Count("id")).order_by("-count"))

        risk_distribution = {
            "Low": qs.filter(risk_score__lt=30).count(),
            "Medium": qs.filter(risk_score__gte=30, risk_score__lt=60).count(),
            "High": qs.filter(risk_score__gte=60, risk_score__lt=80).count(),
            "Critical": qs.filter(risk_score__gte=80).count(),
        }

        return Response(
            {
                "total_incidents": total,
                "high_risk_count": high_risk,
                "pending_count": pending,
                "verified_count": verified,
                "false_alarm_count": false_alarms,
                "false_alarm_rate": round((false_alarms / total) * 100, 1) if total else 0.0,
                "by_category": by_category,
                "by_camera": by_camera,
                "risk_distribution": risk_distribution,
            }
        )
