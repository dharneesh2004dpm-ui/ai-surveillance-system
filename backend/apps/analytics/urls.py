from django.urls import path
from apps.analytics.views import HourlyAnalyticsView, SummaryAnalyticsView

urlpatterns = [
    path("hourly/", HourlyAnalyticsView.as_view(), name="analytics-hourly"),
    path("summary/", SummaryAnalyticsView.as_view(), name="analytics-summary"),
]
