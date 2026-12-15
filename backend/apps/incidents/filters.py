from __future__ import annotations

import django_filters
from apps.incidents.models import IncidentAlert


class IncidentAlertFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(field_name="threat_type", lookup_expr="icontains")
    camera = django_filters.NumberFilter(field_name="camera_id")
    verification_status = django_filters.CharFilter(field_name="verification_status", lookup_expr="iexact")
    date_from = django_filters.IsoDateTimeFilter(field_name="timestamp", lookup_expr="gte")
    date_to = django_filters.IsoDateTimeFilter(field_name="timestamp", lookup_expr="lte")
    min_risk = django_filters.NumberFilter(field_name="risk_score", lookup_expr="gte")
    max_risk = django_filters.NumberFilter(field_name="risk_score", lookup_expr="lte")
    risk_level = django_filters.CharFilter(method="filter_risk_level")

    class Meta:
        model = IncidentAlert
        fields = ["category", "camera", "verification_status", "date_from", "date_to", "min_risk", "max_risk"]

    def filter_risk_level(self, queryset, name, value: str):
        lvl = value.strip().lower()
        ranges = {"low": (0, 29), "medium": (30, 59), "high": (60, 79), "critical": (80, 100)}
        if lvl not in ranges:
            return queryset
        lo, hi = ranges[lvl]
        return queryset.filter(risk_score__gte=lo, risk_score__lte=hi)
