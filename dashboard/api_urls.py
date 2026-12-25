from django.urls import path

from . import api

app_name = "dashboard_api"

urlpatterns = [
    path("stats/", api.DashboardStatsAPI.as_view(), name="stats"),
    path("browser-coverage/", api.BrowserCoverageAPI.as_view(), name="browser_coverage"),
    path("recovery-overview/", api.RecoveryOverviewAPI.as_view(), name="recovery_overview"),
]
