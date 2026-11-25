from django import forms
from .models import Farm, Field, CropPlanting


class FarmForm(forms.ModelForm):
    """Form for creating/editing farms."""

    class Meta:
        model = Farm
        fields = ["name", "description", "location_name"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
        }


class FieldForm(forms.ModelForm):
    """Form for creating/editing fields."""

    class Meta:
        model = Field
        fields = ["name", "description", "soil_type", "area_hectares"]
        widgets = {
            "soil_type": forms.Select(choices=[
                ("sandy", "Sandy"),
                ("clay", "Clay"),
                ("loamy", "Loamy"),
                ("silty", "Silty"),
                ("peat", "Peat"),
                ("chalky", "Chalky"),
            ]),
            "area_hectares": forms.NumberInput(attrs={"step": "0.01"}),
        }


class CropPlantingForm(forms.ModelForm):
    """Form for creating/editing crop plantings."""

    class Meta:
        model = CropPlanting
        fields = ["crop_type", "variety", "planting_date", "expected_harvest_date", "status", "area_hectares", "notes"]
        widgets = {
            "planting_date": forms.DateInput(attrs={"type": "date"}),
            "expected_harvest_date": forms.DateInput(attrs={"type": "date"}),
            "area_hectares": forms.NumberInput(attrs={"step": "0.01"}),
            "status": forms.Select(choices=[
                ("planted", "Planted"),
                ("growing", "Growing"),
                ("flowering", "Flowering"),
                ("fruiting", "Fruiting"),
                ("harvested", "Harvested"),
                ("failed", "Failed"),
            ]),
        }