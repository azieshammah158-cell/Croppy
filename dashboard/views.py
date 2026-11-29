import logging

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.db.models import Count
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from dashboard.models import OutbreakAlert
from reports.models import DiseaseReport
from reports.views import report_csv_export  # re-exported for dashboard URLs

logger = logging.getLogger(__name__)


@require_GET
def healthz(request):
    """Health probe for deployment platforms: checks the app and database."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception:
        logger.exception("Health check failed: database unreachable")
        return JsonResponse(
            {"status": "error", "database": "unavailable"}, status=503
        )

    return JsonResponse({"status": "ok", "database": "ok"})


def _visible_reports(profile):
    """Reports a user is allowed to see, based on role."""
    if profile.role == "farmer":
        return DiseaseReport.objects.filter(reporter=profile)
    if profile.role in ("agronomist", "admin"):
        return DiseaseReport.objects.all()
    return DiseaseReport.objects.none()


@login_required
def dashboard_index(request):
    """Main dashboard showing report stats, charts, map and alerts."""
    profile = request.user.profile
    reports = _visible_reports(profile).select_related(
        "reporter", "crop_planting", "diagnosis"
    ).prefetch_related("images")

    # Summary cards
    total_reports = reports.count()
    active_alerts = OutbreakAlert.objects.filter(status="active")

    # Doughnut chart: reports per predicted disease
    disease_rows = (
        reports.filter(diagnosis__isnull=False)
        .values("diagnosis__predicted_disease")
        .annotate(total=Count("id"))
        .order_by("-total")
    )
    disease_labels = [row["diagnosis__predicted_disease"] for row in disease_rows]
    disease_counts = [row["total"] for row in disease_rows]

    # Bar chart: reports per severity
    severity_rows = (
        reports.values("severity").annotate(total=Count("id")).order_by("severity")
    )
    severity_map = {row["severity"]: row["total"] for row in severity_rows}
    severity_labels = [label for value, label in DiseaseReport.SeverityChoices.choices]
    severity_counts = [
        severity_map.get(value, 0)
        for value, _ in DiseaseReport.SeverityChoices.choices
    ]

    # Map markers
    map_points = [
        {
            "lat": float(report.gps_lat),
            "lng": float(report.gps_lng),
            "label": report.predicted_disease or "Undiagnosed",
            "date": report.date_observed.strftime("%Y-%m-%d"),
        }
        for report in reports
        if report.gps_lat is not None and report.gps_lng is not None
    ]

    return render(
        request,
        "dashboard/index.html",
        {
            "reports": reports[:10],
            "total_reports": total_reports,
            "alerts": active_alerts,
            "disease_labels": disease_labels,
            "disease_counts": disease_counts,
            "severity_labels": severity_labels,
            "severity_counts": severity_counts,
            "map_points": map_points,
        },
    )


@login_required
def outbreak_alerts(request):
    """View outbreak alerts (agronomists and admins only)."""
    profile = request.user.profile

    if profile.role not in ("agronomist", "admin"):
        messages.error(request, "You don't have permission to view outbreak alerts.")
        return redirect("dashboard:index")

    alerts = OutbreakAlert.objects.all()

    return render(request, "dashboard/alerts.html", {"alerts": alerts})
