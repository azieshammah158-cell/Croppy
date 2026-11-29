"""Model tests for the crop disease monitoring project."""

import pytest
from datetime import date, timedelta

from accounts.models import FarmerPreferences, Profile
from farms.models import CropPlanting, Farm, Field
from knowledge.models import Disease, DiseaseImage
from reports.models import (
    Diagnosis,
    DiseaseReport,
    ReportImage,
    TreatmentRecommendation,
)
from tests.conftest import (
    CropPlantingFactory,
    DiagnosisFactory,
    DiseaseFactory,
    DiseaseReportFactory,
    FarmFactory,
    FieldFactory,
    ReportImageFactory,
    TreatmentRecommendationFactory,
    UserFactory,
)

pytestmark = pytest.mark.django_db


def test_profile_defaults_to_farmer():
    user = UserFactory()
    assert user.profile.role == "farmer"
    assert str(user.profile) == f"{user.username} (farmer)"


def test_profile_role_choices():
    user = UserFactory(profile={"role": "agronomist"})
    assert user.profile.role == "agronomist"
    assert dict(Profile.ROLE_CHOICES)["agronomist"] == "Agronomist"


def test_farmer_preferences_str():
    user = UserFactory()
    prefs = FarmerPreferences.objects.create(user=user)
    assert str(prefs) == f"Preferences for {user.username}"


def test_farm_str_and_absolute_url(sample_farm):
    assert str(sample_farm) == sample_farm.name
    assert sample_farm.get_absolute_url() == f"/farms/{sample_farm.pk}/"


def test_field_str_and_decimal_area(sample_field):
    assert str(sample_field) == f"{sample_field.name} ({sample_field.farm.name})"
    assert float(sample_field.area_hectares) == 12.5


def test_crop_planting_harvest_properties():
    crop = CropPlantingFactory(
        planting_date=date.today() - timedelta(days=10),
        expected_harvest_date=date.today() + timedelta(days=20),
    )
    assert crop.days_until_harvest == 20
    assert crop.is_near_harvest is True
    assert "Wheat" in str(crop)


def test_crop_planting_harvest_date_in_past():
    crop = CropPlantingFactory(
        expected_harvest_date=date.today() - timedelta(days=5),
    )
    assert crop.days_until_harvest == 0
    assert crop.is_near_harvest is False


def test_disease_str_and_defaults():
    disease = DiseaseFactory(name="Late Blight")
    assert str(disease) == "Late Blight"
    assert disease.is_active is True
    assert disease.symptoms == {}


def test_disease_image_str(sample_disease):
    image = DiseaseImage.objects.create(
        disease=sample_disease, image="diseases/samples/one.jpg"
    )
    assert str(image) == f"Sample image for {sample_disease.name}"


def test_disease_report_defaults_and_str():
    report = DiseaseReportFactory()
    assert report.severity == 3
    assert report.symptoms_checklist == ["spots", "yellowing"]
    assert str(report).startswith("Report by ")
    assert str(report).endswith(" - Unknown")


def test_disease_report_predicted_disease_property(sample_report):
    assert sample_report.predicted_disease is None
    DiagnosisFactory(report=sample_report, predicted_disease="early_blight")
    fresh = DiseaseReport.objects.get(pk=sample_report.pk)
    assert fresh.predicted_disease == "early_blight"
    assert "early_blight" in str(fresh)


def test_disease_report_alert_key(sample_report):
    assert sample_report.alert_key.endswith(sample_report.date_observed.date().isoformat())


def test_report_image_related_name(sample_report):
    ReportImageFactory(report=sample_report)
    assert sample_report.images.count() == 1
    assert str(sample_report.images.first()) == f"Image for report {sample_report.id}"


def test_diagnosis_str_and_status_helpers(sample_diagnosis):
    assert "Diagnosis for report" in str(sample_diagnosis)
    assert sample_diagnosis.is_predicted is True
    assert sample_diagnosis.is_override is False
    assert sample_diagnosis.is_manual is False


def test_diagnosis_is_linked_to_report(sample_diagnosis):
    assert sample_diagnosis.report.diagnosis == sample_diagnosis


def test_treatment_recommendation_str_and_defaults():
    rec = TreatmentRecommendationFactory(disease="Rust")
    assert str(rec) == "Treatment for Rust"
    assert rec.effectiveness_rating == 4
    assert rec.category == "Chemical"


def test_deleting_farm_cascades_fields_and_nulls_reports(sample_report):
    field = sample_report.crop_planting.field
    farm = field.farm
    report_id = sample_report.id
    farm.delete()
    assert not Field.objects.filter(pk=field.pk).exists()
    # Reports survive but lose their crop planting link
    report = DiseaseReport.objects.get(pk=report_id)
    assert report.crop_planting is None
