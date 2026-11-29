from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone


def report_image_upload_path(instance, filename):
    return f"reports/{instance.report.id}/images/{filename}"


def report_upload_path(instance, filename):
    return f"reports/{instance.id}/original/{filename}"


ReportDiseaseChecklistChoices = [
    ("yellowing", "Yellowing leaves"),
    ("wilting", "Wilting"),
    ("spots", "Spots or lesions"),
    ("mold", "Mold or fuzzy growth"),
    ("blight", "Blight"),
    ("rust", "Rust"),
    ("canker", "Canker"),
    (" deformity", "Plant deformity"),
    ("other", "Other"),
]


class DiseaseReport(models.Model):
    """A disease report submitted by a farmer"""

    class SeverityChoices(models.IntegerChoices):
        VERY_LOW = 1, "Very Low (1)"
        LOW = 2, "Low (2)"
        MODERATE = 3, "Moderate (3)"
        HIGH = 4, "High (4)"
        VERY_HIGH = 5, "Very High (5)"

    reporter = models.ForeignKey(
        "accounts.Profile",
        on_delete=models.CASCADE,
        related_name="reports",
    )
    # The crop planting this report relates to (can be null for general field reports)
    crop_planting = models.ForeignKey(
        "farms.CropPlanting",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reports",
    )
    date_observed = models.DateTimeField()
    gps_lat = models.DecimalField(
        max_digits=9, decimal_places=7, null=True, blank=True
    )
    gps_lng = models.DecimalField(
        max_digits=10, decimal_places=7, null=True, blank=True
    )
    symptoms_free_text = models.TextField()
    symptoms_checklist = models.JSONField(
        default=list,
        help_text="Selected checklist items from ReportDiseaseChecklistChoices",
    )
    severity = models.IntegerField(
        choices=SeverityChoices.choices,
        default=SeverityChoices.MODERATE,
    )
    is_anonymous = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Disease Report"
        verbose_name_plural = "Disease Reports"
        ordering = ["-date_observed"]
        indexes = [
            models.Index(fields=["-date_observed"]),
            models.Index(fields=["gps_lat", "gps_lng"]),
        ]

    def __str__(self):
        disease = self.predicted_disease or "Unknown"
        return f"Report by {self.reporter.user.username} on {self.date_observed.date()} - {disease}"

    @property
    def predicted_disease(self):
        """Disease name from the linked diagnosis, or None if not diagnosed."""
        try:
            return self.diagnosis.predicted_disease
        except Diagnosis.DoesNotExist:
            return None

    @property
    def alert_key(self):
        """Key for outbreak detection: disease + time + location"""
        return f"{self.predicted_disease or 'unknown'}_{self.date_observed.date()}"


class ReportImage(models.Model):
    """Images attached to a disease report"""

    report = models.ForeignKey(
        DiseaseReport,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(
        upload_to=report_image_upload_path,
    )
    caption = models.CharField(max_length=200, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Report Image"
        verbose_name_plural = "Report Images"
        ordering = ["uploaded_at"]

    def __str__(self):
        return f"Image for report {self.report.id}"


# Diagnosis model to store prediction and review info
class Diagnosis(models.Model):
    """Diagnosis result for a disease report"""

    class DiagnosisStatusChoices(models.TextChoices):
        PREDICTED = "predicted", "Predicted (original)"
        OVERridden = "overridden", "Overridden by agronomist"
        MANUAL = "manual", "Manually entered"

    report = models.OneToOneField(
        DiseaseReport,
        on_delete=models.CASCADE,
        related_name="diagnosis",
    )
    predicted_disease = models.CharField(max_length=200)
    confidence = models.FloatField()  # 0.0 to 1.0
    raw_prediction = models.JSONField(
        default=dict,
        help_text="Raw output from the ML model",
    )
    recommended_treatment = models.TextField(
        help_text="Recommended treatment based on prediction"
    )
    status = models.CharField(
        max_length=20,
        choices=DiagnosisStatusChoices.choices,
        default=DiagnosisStatusChoices.PREDICTED,
    )
    reviewed_by = models.ForeignKey(
        "accounts.Profile",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_diagnoses",
    )
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Diagnosis"
        verbose_name_plural = "Diagnoses"
        indexes = [
            models.Index(fields=["status", "predicted_disease"]),
        ]

    def __str__(self):
        return f"Diagnosis for report {self.report.id}: {self.predicted_disease} ({self.get_status_display()})"

    @property
    def is_override(self):
        return self.status == self.DiagnosisStatusChoices.OVERridden

    @property
    def is_predicted(self):
        return self.status == self.DiagnosisStatusChoices.PREDICTED

    @property
    def is_manual(self):
        return self.status == self.DiagnosisStatusChoices.MANUAL


class TreatmentRecommendation(models.Model):
    """Detailed treatment recommendations linked to diseases"""

    disease = models.CharField(max_length=200)
    treatment = models.TextField()
    category = models.CharField(max_length=100, blank=True)
    effectiveness_rating = models.IntegerField(
        default=3,
        help_text="1-5 scale, 5 being most effective",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Treatment Recommendation"
        verbose_name_plural = "Treatment Recommendations"

    def __str__(self):
        return f"Treatment for {self.disease}"