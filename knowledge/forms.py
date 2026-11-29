from django import forms
from .models import Disease


class DiseaseForm(forms.ModelForm):
    """Form for creating/editing diseases."""

    class Meta:
        model = Disease
        fields = [
            "name",
            "scientific_name",
            "description",
            "crops_affected",
            "symptoms",
            "causes",
            "prevention",
            "treatment",
            "sample_image",
            "is_active",
        ]
        widgets = {
            "symptoms": forms.Textarea(attrs={"rows": 3}),
            "causes": forms.Textarea(attrs={"rows": 3}),
            "prevention": forms.Textarea(attrs={"rows": 3}),
            "treatment": forms.Textarea(attrs={"rows": 3}),
        }