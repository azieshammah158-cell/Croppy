import csv
import io
import os
from datetime import datetime, timedelta
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.utils import timezone
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from reports.models import (
    Diagnosis,
    DiseaseReport,
    ReportDiseaseChecklistChoices,
    ReportImage,
)
from farms.models import CropPlanting
from accounts.models import Profile
from reports.forms import DiseaseReportForm
from diagnosis.services import validate_and_process_image, run_diagnosis
from diagnosis.views import get_treatment_recommendation


# ── Report List Views ─────────────────────────────────────────────────

@login_required
def report_list(request):
    """List reports based on user role."""
    user = request.user
    profile = user.profile

    if profile.role == "farmer":
        reports = DiseaseReport.objects.filter(reporter=profile).select_related(
            "reporter", "crop_planting"
        ).prefetch_related("images", "diagnosis")
    elif profile.role in ("agronomist", "admin"):
        reports = DiseaseReport.objects.all().select_related(
            "reporter", "crop_planting"
        ).prefetch_related("images", "diagnosis")
    else:
        reports = DiseaseReport.objects.none()

    # Apply filters if provided
    date_from = request.GET.get("date_from")
    date_to = request.GET.get("date_to")
    crop_filter = request.GET.get("crop")
    disease_filter = request.GET.get("disease")

    if date_from:
        reports = reports.filter(date_observed__date__gte=date_from)
    if date_to:
        reports = reports.filter(date_observed__date__lte=date_to)
    if crop_filter:
        reports = reports.filter(crop_planting__crop_type__icontains=crop_filter)
    if disease_filter:
        reports = reports.filter(
            diagnosis__predicted_disease__icontains=disease_filter
        )

    # Get distinct crop types and diseases for filter dropdowns
    crops = (
        DiseaseReport.objects.values_list(
            "crop_planting__crop_type", flat=True
        )
        .distinct()
        .exclude(crop_planting__crop_type__isnull=True)
    )
    diseases = (
        DiseaseReport.objects.values_list(
            "diagnosis__predicted_disease", flat=True
        )
        .distinct()
        .exclude(diagnosis__predicted_disease__isnull=True)
    )

    return render(
        request,
        "reports/report_list.html",
        {
            "reports": reports,
            "crops": crops,
            "diseases": diseases,
            "date_from": date_from or "",
            "date_to": date_to or "",
            "crop_filter": crop_filter or "",
            "disease_filter": disease_filter or "",
        },
    )


# ── Report CRUD Views ─────────────────────────────────────────────────

class ReportCreateView(LoginRequiredMixin, CreateView):
    """Farmer creates a new disease report with images."""

    model = DiseaseReport
    form_class = DiseaseReportForm
    template_name = "reports/report_form.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        # reporter is set on the object in form_valid via form.save(commit=False)
        return kwargs

    def form_valid(self, form):
        # Handle image uploads
        uploaded_files = self.request.FILES.getlist("images")

        validation_error = None
        for uploaded_file in uploaded_files:
            temp_path, error = validate_and_process_image(uploaded_file)
            if temp_path and os.path.exists(temp_path):
                os.remove(temp_path)
            if error:
                validation_error = error
                break
        if validation_error:
            return self.form_invalid_with_error(form, validation_error)

        with transaction.atomic():
            self.object = form.save(commit=False)
            self.object.reporter = self.request.user.profile
            self.object.save()

            for uploaded_file in uploaded_files:
                ReportImage.objects.create(report=self.object, image=uploaded_file)

            # Run diagnosis on the first image so the report gets a prediction
            if uploaded_files:
                first_image = self.object.images.first()
                result = run_diagnosis(first_image.image.path)
                Diagnosis.objects.create(
                    report=self.object,
                    predicted_disease=result.get("disease_slug", "healthy"),
                    confidence=result.get("confidence", 0.5),
                    raw_prediction=result.get("raw", {}),
                    recommended_treatment=get_treatment_recommendation(
                        result.get("disease_slug", "healthy")
                    ),
                )

        return redirect(self.get_success_url())

    def form_invalid_with_error(self, form, error):
        messages.error(self.request, error)
        return self.form_invalid(form)

    def get_success_url(self):
        return reverse("reports:report_detail", args=[self.object.pk])


class ReportDetailView(LoginRequiredMixin, DetailView):
    """Display report details."""

    model = DiseaseReport
    template_name = "reports/report_detail.html"
    pk_url_kwarg = "report_pk"

    def get_queryset(self):
        qs = super().get_queryset()
        profile = self.request.user.profile
        if profile.role in ("agronomist", "admin"):
            return qs
        return qs.filter(reporter=profile)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        report = self.object
        ctx["report"] = report
        # Add diagnosis if exists
        ctx["diagnosis"] = getattr(report, "diagnosis", None)
        # Add images
        ctx["images"] = report.images.all()
        # Add checklist choices for display
        ctx["checklist_choices"] = ReportDiseaseChecklistChoices
        return ctx


class ReportUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = DiseaseReport
    form_class = DiseaseReportForm
    template_name = "reports/report_form.html"
    pk_url_kwarg = "report_pk"

    def test_func(self):
        report = self.get_object()
        profile = self.request.user.profile
        # Reporter can edit their own report
        if profile == report.reporter:
            return True
        # Agronomists/admins can edit any
        if profile.role in ("agronomist", "admin"):
            return True
        return False

    def get_success_url(self):
        return reverse("reports:report_detail", args=[self.object.pk])


class ReportDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = DiseaseReport
    template_name = "reports/report_confirm_delete.html"
    success_url = reverse_lazy("reports:report_list")
    pk_url_kwarg = "report_pk"

    def test_func(self):
        report = self.get_object()
        profile = self.request.user.profile
        # Reporter can delete their own
        if profile == report.reporter:
            return True
        # Agronomists/admins can delete any
        if profile.role in ("agronomist", "admin"):
            return True
        return False


# ── Report diagnosis view ─────────────────────────────────────────────

@login_required
def report_diagnose(request, report_pk):
    """Run diagnosis on a report's images.

    Agronomists can review and override; original prediction is kept.
    """
    report = get_object_or_404(DiseaseReport, pk=report_pk)
    profile = request.user.profile

    # Check permissions: reporter can submit, agronomist can review
    can_review = profile.role in ("agronomist", "admin")
    
    diagnosis = getattr(report, "diagnosis", None)

    if request.method == "POST":
        if not can_review and profile != report.reporter:
            messages.error(request, "You don't have permission to diagnose this report.")
            return redirect("reports:report_detail", report_pk=report.pk)

        # If agronomist is overriding
        if can_review and profile.role in ("agronomist", "admin"):
            # Get the override data
            new_disease = request.POST.get("new_disease")
            new_confidence = float(request.POST.get("new_confidence", "0.5"))
            override_notes = request.POST.get("override_notes", "")
            
            # Update (or create) the diagnosis
            previous = diagnosis.predicted_disease if diagnosis else ""
            if diagnosis is None:
                diagnosis = Diagnosis(report=report, confidence=new_confidence)
            diagnosis.predicted_disease = new_disease or previous or "healthy"
            diagnosis.confidence = new_confidence
            diagnosis.status = Diagnosis.DiagnosisStatusChoices.OVERridden
            diagnosis.reviewed_by = profile
            diagnosis.reviewed_at = timezone.now()
            diagnosis.recommended_treatment = override_notes or get_treatment_recommendation(
                diagnosis.predicted_disease
            )
            diagnosis.save()

            messages.success(
                request, f"Diagnosis overridden: {diagnosis.predicted_disease}"
            )
        else:
            # Reporter submitting new diagnosis
            # Run diagnosis on the report's images
            images = report.images.all()
            if images.exists():
                # Use the first image for diagnosis
                image = images.first()
                try:
                    result = run_diagnosis(str(image.image.path))
                    if diagnosis is None:
                        diagnosis = Diagnosis(report=report)
                    diagnosis.predicted_disease = result.get("disease_slug", "healthy")
                    diagnosis.confidence = result.get("confidence", 0.5)
                    diagnosis.raw_prediction = result.get("raw", {})
                    diagnosis.status = Diagnosis.DiagnosisStatusChoices.PREDICTED
                    diagnosis.recommended_treatment = get_treatment_recommendation(
                        diagnosis.predicted_disease
                    )
                    diagnosis.save()
                    messages.success(request, f"Diagnosis completed: {diagnosis.predicted_disease}")
                except Exception as e:
                    messages.error(request, f"Diagnosis failed: {str(e)}")
            else:
                messages.warning(request, "No images attached to this report for diagnosis.")

        return redirect("reports:report_detail", report_pk=report.pk)

    # Get treatment recommendation for current diagnosis
    treatment = (
        get_treatment_recommendation(diagnosis.predicted_disease)
        if diagnosis
        else ""
    )
    
    return render(
        request,
        "reports/report_diagnose.html",
        {
            "report": report,
            "diagnosis": diagnosis,
            "can_review": can_review,
            "treatment": treatment,
        },
    )


# ── CSV Export ────────────────────────────────────────────────────────

@login_required
def report_csv_export(request):
    """Export reports as CSV.

    Agronomists can export all; farmers export only their own.
    """
    user = request.user
    profile = user.profile

    if profile.role == "farmer":
        reports = DiseaseReport.objects.filter(reporter=profile)
    elif profile.role in ("agronomist", "admin"):
        reports = DiseaseReport.objects.all()
    else:
        reports = DiseaseReport.objects.none()

    # Apply same filters as report_list
    date_from = request.GET.get("date_from")
    date_to = request.GET.get("date_to")
    crop_filter = request.GET.get("crop")
    disease_filter = request.GET.get("disease")

    if date_from:
        reports = reports.filter(date_observed__date__gte=date_from)
    if date_to:
        reports = reports.filter(date_observed__date__lte=date_to)
    if crop_filter:
        reports = reports.filter(crop_planting__crop_type__icontains=crop_filter)
    if disease_filter:
        reports = reports.filter(diagnosis__predicted_disease__icontains=disease_filter)

    # Create CSV response
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = (
        f'attachment; filename="reports_{datetime.now().strftime("%Y%m%d")}.csv"'
    )

    writer = csv.writer(response)
    # Header row
    writer.writerow([
        "Report ID",
        "Date Observed",
        "Reporter",
        "Crop Type",
        "Variety",
        "Severity",
        "Symptoms (Free Text)",
        "Symptoms (Checklist)",
        "GPS Lat",
        "GPS Lng",
        "Predicted Disease",
        "Confidence",
        "Status",
    ])

    # Data rows
    for report in reports.select_related("reporter", "crop_planting", "diagnosis"):
        diagnosis = getattr(report, "diagnosis", None)
        writer.writerow([
            report.pk,
            report.date_observed.strftime("%Y-%m-%d"),
            report.reporter.user.username,
            report.crop_planting.crop_type if report.crop_planting else "",
            report.crop_planting.variety if report.crop_planting else "",
            report.get_severity_display(),
            report.symptoms_free_text,
            ", ".join(report.symptoms_checklist) if report.symptoms_checklist else "",
            report.gps_lat or "",
            report.gps_lng or "",
            report.predicted_disease or "",
            diagnosis.confidence if diagnosis else "",
            diagnosis.get_status_display() if diagnosis else "",
        ])

    return response