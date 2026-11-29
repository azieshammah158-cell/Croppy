from django.db import models
from django.utils import timezone


class OutbreakAlert(models.Model):
    """Flag a possible disease outbreak"""

    class AlertStatusChoices(models.TextChoices):
        ACTIVE = "active", "Active"
        RESOLVED = "resolved", "Resolved"
        FALSE_POSITIVE = "false_positive", "False Positive"

    disease_name = models.CharField(max_length=200)
    min_reports = models.IntegerField(
        help_text="Configured threshold: minimum number of reports"
    )
    max_days = models.IntegerField(
        help_text="Configured threshold: maximum days window"
    )
    max_km = models.FloatField(
        help_text="Configured threshold: maximum distance in km"
    )
    current_report_count = models.IntegerField(
        default=0,
        help_text="Current number of reports meeting the criteria",
    )
    center_lat = models.DecimalField(
        max_digits=9, decimal_places=7, null=True, blank=True
    )
    center_lng = models.DecimalField(
        max_digits=10, decimal_places=7, null=True, blank=True
    )
    status = models.CharField(
        max_length=20,
        choices=AlertStatusChoices.choices,
        default=AlertStatusChoices.ACTIVE,
    )
    triggered_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    auto_resolved = models.BooleanField(
        default=False,
        help_text="Was automatically resolved (no new reports)",
    )
    notes = models.TextField(blank=True)

    class Meta:
        verbose_name = "Outbreak Alert"
        verbose_name_plural = "Outbreak Alerts"
        ordering = ["-triggered_at"]
        indexes = [
            models.Index(fields=["disease_name", "status"]),
        ]

    def __str__(self):
        return f"Outbreak alert: {self.disease_name} ({self.current_report_count} reports)"

    @property
    def is_active(self):
        return self.status == self.AlertStatusChoices.ACTIVE

    def resolve(self):
        self.status = self.AlertStatusChoices.RESOLVED
        self.resolved_at = timezone.now()
        self.save(update_fields=["status", "resolved_at"])


class DashboardFilterPreference(models.Model):
    """User's saved dashboard filters"""

    user = models.ForeignKey(
        "accounts.Profile",
        on_delete=models.CASCADE,
        related_name="dashboard_filters",
    )
    crop_filter = models.CharField(
        max_length=200, blank=True,
        help_text="Filter by crop type",
    )
    disease_filter = models.CharField(
        max_length=200, blank=True,
        help_text="Filter by disease name",
    )
    date_from = models.DateField(null=True, blank=True)
    date_to = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Dashboard Filter Preference"
        verbose_name_plural = "Dashboard Filter Preferences"
        unique_together = ["user", "crop_filter", "disease_filter", "date_from", "date_to"]

    def __str__(self):
        return f"Filters for {self.user.user.username}"