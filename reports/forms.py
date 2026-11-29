from django import forms
from .models import DiseaseReport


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


class DiseaseReportForm(forms.ModelForm):
    """Form for creating/editing disease reports."""

    class Meta:
        model = DiseaseReport
        fields = [
            "crop_planting",
            "date_observed",
            "gps_lat",
            "gps_lng",
            "symptoms_free_text",
            "symptoms_checklist",
            "severity",
            "is_anonymous",
        ]
        widgets = {
            "symptoms_checklist": forms.SelectMultiple(choices=ReportDiseaseChecklistChoices),
            "date_observed": forms.DateInput(attrs={"type": "date"}),
            "gps_lat": forms.NumberInput(attrs={"step": "0.0000001"}),
            "gps_lng": forms.NumberInput(attrs={"step": "0.0000001"}),
        }