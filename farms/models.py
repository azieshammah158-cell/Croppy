from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone


def farm_upload_path(instance, filename):
    return f"farms/{instance.farm.id}/images/{filename}"


CropStatusChoices = [
    ("planted", "Planted"),
    ("growing", "Growing"),
    ("flowering", "Flowering"),
    ("fruiting", "Fruiting"),
    ("harvested", "Harvested"),
    ("failed", "Failed"),
]


class Farm(models.Model):
    """Farmer's farm"""

    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        "accounts.Profile", on_delete=models.CASCADE, related_name="farms"
    )
    location_name = models.CharField(max_length=200, blank=True)
    # Optional: we'll use GPS coordinates on fields
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Farm"
        verbose_name_plural = "Farms"
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("farms:farm_detail", args=[self.pk])


class Field(models.Model):
    """A field within a farm"""

    SOIL_TYPE_CHOICES = [
        ("sandy", "Sandy"),
        ("clay", "Clay"),
        ("loamy", "Loamy"),
        ("silty", "Silty"),
        ("peat", "Peat"),
        ("chalky", "Chalky"),
    ]

    farm = models.ForeignKey(
        Farm,
        on_delete=models.CASCADE,
        related_name="fields",
    )
    name = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    soil_type = models.CharField(
        max_length=20, choices=SOIL_TYPE_CHOICES, default="loamy"
    )
    area_hectares = models.DecimalField(
        max_digits=6, decimal_places=2, default=0.01
    )
    gps_lat = models.DecimalField(
        max_digits=9, decimal_places=7, null=True, blank=True
    )
    gps_lng = models.DecimalField(
        max_digits=10, decimal_places=7, null=True, blank=True
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Field"
        verbose_name_plural = "Fields"
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.farm.name})"

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("farms:field_detail", args=[self.pk])


class CropPlanting(models.Model):
    """Crop planting within a field"""

    STATUS_CHOICES = CropStatusChoices

    field = models.ForeignKey(
        Field,
        on_delete=models.CASCADE,
        related_name="plantings",
    )
    crop_type = models.CharField(max_length=200)
    variety = models.CharField(max_length=200, blank=True)
    planting_date = models.DateField()
    expected_harvest_date = models.DateField()
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default="planted"
    )
    area_hectares = models.DecimalField(
        max_digits=6, decimal_places=2, default=0.01
    )
    notes = models.TextField(blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Crop Planting"
        verbose_name_plural = "Crop Plantings"
        ordering = ["-planting_date"]

    def __str__(self):
        return f"{self.crop_type} ({self.variety}) - {self.field.name}"

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse("farms:crop_detail", args=[self.field_id, self.pk])

    @property
    def days_until_harvest(self):
        from django.utils import timezone as tz
        delta = self.expected_harvest_date - tz.now().date()
        return max(delta.days, 0)

    @property
    def is_near_harvest(self):
        from django.utils import timezone as tz
        delta = self.expected_harvest_date - tz.now().date()
        return 0 <= delta.days <= 30