"""Pytest fixtures and factories for the Crop Disease Monitoring project."""

from datetime import date, timedelta
from io import BytesIO

import factory
import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone
from PIL import Image

from accounts.models import Profile
from farms.models import CropPlanting, Farm, Field
from knowledge.models import Disease, DiseaseImage
from reports.models import (
    Diagnosis,
    DiseaseReport,
    ReportImage,
    TreatmentRecommendation,
)

User = get_user_model()


def make_image(name="test_image.jpg", color="red"):
    """Return an in-memory JPEG suitable for upload/ImageField use."""
    image = Image.new("RGB", (64, 64), color=color)
    buffer = BytesIO()
    image.save(buffer, format="JPEG")
    buffer.name = name
    buffer.seek(0)
    return buffer


# ── User & Profile ────────────────────────────────────────────────────


class UserFactory(factory.django.DjangoModelFactory):
    """Creates a user together with a Profile.

    Pass ``profile={"role": "agronomist"}`` to pick the role, or
    ``profile=False`` to skip profile creation entirely.
    """

    class Meta:
        model = User
        # Post-generation declarations (profile) never change persisted
        # columns, so the extra save after them is pointless and factory_boy
        # 3.3+ warns about it. The password is hashed at creation time by
        # factory.django.Password, so nothing depends on that re-save.
        skip_postgeneration_save = True

    username = factory.Sequence(lambda n: f"user{n}")
    email = factory.Sequence(lambda n: f"user{n}@example.com")
    first_name = factory.Faker("first_name")
    last_name = factory.Faker("last_name")
    password = factory.django.Password("testpassword")

    @factory.post_generation
    def profile(self, create, extracted, **kwargs):
        if not create or extracted is False:
            return
        role = extracted.get("role", "farmer") if isinstance(extracted, dict) else "farmer"
        profile, _ = Profile.objects.get_or_create(user=self)
        if profile.role != role:
            profile.role = role
            profile.save(update_fields=["role"])


class ProfileFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Profile
        django_get_or_create = ("user",)

    user = factory.SubFactory(UserFactory, profile=False)
    role = "farmer"


# ── Farms ─────────────────────────────────────────────────────────────


class FarmFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Farm

    name = factory.Sequence(lambda n: f"Farm {n}")
    description = factory.Faker("sentence", nb_words=5)
    owner = factory.SubFactory(ProfileFactory)


class FieldFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Field

    farm = factory.SubFactory(FarmFactory)
    name = factory.Sequence(lambda n: f"Field {n}")
    soil_type = "loamy"
    area_hectares = "12.50"
    gps_lat = "35.1234567"
    gps_lng = "-100.1234567"


class CropPlantingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CropPlanting

    field = factory.SubFactory(FieldFactory)
    crop_type = "Wheat"
    variety = "Winter Wheat"
    planting_date = factory.LazyFunction(lambda: date.today() - timedelta(days=30))
    expected_harvest_date = factory.LazyFunction(
        lambda: date.today() + timedelta(days=90)
    )
    status = "growing"
    area_hectares = "10.00"


# ── Knowledge base ────────────────────────────────────────────────────


class DiseaseFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Disease

    name = factory.Sequence(lambda n: f"Disease {n}")
    scientific_name = factory.Faker("word")
    description = factory.Faker("sentence", nb_words=10)
    symptoms = factory.LazyFunction(dict)
    causes = factory.Faker("sentence", nb_words=8)
    prevention = factory.Faker("sentence", nb_words=8)
    treatment = factory.Faker("sentence", nb_words=8)
    is_active = True


class DiseaseImageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DiseaseImage

    disease = factory.SubFactory(DiseaseFactory)
    image = factory.django.ImageField()
    caption = factory.Faker("sentence", nb_words=3)


# ── Reports ───────────────────────────────────────────────────────────


class DiseaseReportFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = DiseaseReport

    reporter = factory.SubFactory(ProfileFactory)
    crop_planting = factory.SubFactory(CropPlantingFactory)
    date_observed = factory.LazyFunction(
        lambda: timezone.now() - timedelta(days=1)
    )
    gps_lat = "35.1234567"
    gps_lng = "-100.1234567"
    symptoms_free_text = "Leaves showing yellow spots along the edges."
    symptoms_checklist = factory.LazyFunction(lambda: ["spots", "yellowing"])
    severity = 3
    is_anonymous = False


class DiagnosisFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Diagnosis

    report = factory.SubFactory(DiseaseReportFactory)
    predicted_disease = "early_blight"
    confidence = 0.85
    raw_prediction = factory.LazyFunction(dict)
    recommended_treatment = "Remove affected leaves and apply fungicide."
    status = "predicted"


class TreatmentRecommendationFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = TreatmentRecommendation

    disease = factory.Sequence(lambda n: f"Disease {n}")
    treatment = "Remove affected leaves and apply a copper-based fungicide."
    category = "Chemical"
    effectiveness_rating = 4


class ReportImageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ReportImage

    report = factory.SubFactory(DiseaseReportFactory)
    image = factory.django.ImageField()
    caption = "Test observation"


# ── Fixtures ──────────────────────────────────────────────────────────


@pytest.fixture
def farmer_user(db):
    return UserFactory(profile={"role": "farmer"})


@pytest.fixture
def agronomist_user(db):
    return UserFactory(profile={"role": "agronomist"})


@pytest.fixture
def admin_user(db):
    return UserFactory(profile={"role": "admin"})


@pytest.fixture
def farmer_profile(farmer_user):
    return farmer_user.profile


@pytest.fixture
def agronomist_profile(agronomist_user):
    return agronomist_user.profile


@pytest.fixture
def admin_profile(admin_user):
    return admin_user.profile


@pytest.fixture
def sample_farm(db, farmer_profile):
    return FarmFactory(owner=farmer_profile)


@pytest.fixture
def sample_field(sample_farm):
    return FieldFactory(farm=sample_farm)


@pytest.fixture
def sample_crop(sample_field):
    return CropPlantingFactory(field=sample_field)


@pytest.fixture
def sample_disease(db):
    return DiseaseFactory(name="Early Blight")


@pytest.fixture
def sample_report(sample_crop, farmer_profile):
    return DiseaseReportFactory(
        reporter=farmer_profile, crop_planting=sample_crop
    )


@pytest.fixture
def sample_diagnosis(sample_report):
    return DiagnosisFactory(report=sample_report, predicted_disease="early_blight")


@pytest.fixture
def sample_image():
    return make_image()
