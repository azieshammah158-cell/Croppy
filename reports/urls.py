from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.report_list, name="report_list"),
    path("create/", views.ReportCreateView.as_view(), name="report_create"),
    path("<int:report_pk>/", views.ReportDetailView.as_view(), name="report_detail"),
    path("<int:report_pk>/edit/", views.ReportUpdateView.as_view(), name="report_edit"),
    path("<int:report_pk>/delete/", views.ReportDeleteView.as_view(), name="report_delete"),
    path("<int:report_pk>/diagnose/", views.report_diagnose, name="report_diagnose"),
    path("export/csv/", views.report_csv_export, name="report_csv_export"),
]