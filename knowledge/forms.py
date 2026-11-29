from django import forms
from .models import Disease


class DiseaseForm(forms.ModelForm):
    """Form for creating/editing diseases."""

    # The model defaults symptoms to {}, but forms.JSONField treats {} as
    # empty, so make the field optional explicitly.
    symptoms = forms.JSONField(
        required=False,
        initial=dict,
        widget=forms.Textarea(attrs={"rows": 3}),
    )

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
            "causes": forms.Textarea(attrs={"rows": 3}),
            "prevention": forms.Textarea(attrs={"rows": 3}),
            "treatment": forms.Textarea(attrs={"rows": 3}),
        }