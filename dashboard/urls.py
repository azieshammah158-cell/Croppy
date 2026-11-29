from django.urls import path

from . import views

app_name = "dashboard"

urlpatterns = [
    path("healthz/", views.healthz, name="healthz"),
    path("", views.dashboard_index, name="index"),
    path("alerts/", views.outbreak_alerts, name="alerts"),
    path("export/csv/", views.report_csv_export, name="csv_export"),
]