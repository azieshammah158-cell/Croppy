from django.db import models


class Disease(models.Model):
    """Admin-managed catalog of diseases"""

    name = models.CharField(max_length=200, unique=True)
    scientific_name = models.CharField(max_length=200, blank=True)
    description = models.TextField(blank=True)
    crops_affected = models.ManyToManyField(
        "farms.CropPlanting",
        related_name="affected_diseases",
        blank=True,
    )
    symptoms = models.JSONField(
        default=dict,
        help_text="Structured symptoms: [{\"name\": \"yellowing\", \"severity\": \"moderate\"}]",
    )
    causes = models.TextField(
        help_text="Known causes or risk factors",
    )
    prevention = models.TextField(
        help_text="Prevention measures",
    )
    treatment = models.TextField(
        help_text="Standard treatment recommendations",
    )
    sample_image = models.ImageField(
        upload_to="diseases/samples/",
        null=True,
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Disease"
        verbose_name_plural = "Diseases"
        ordering = ["name"]

    def __str__(self):
        return self.name


class DiseaseImage(models.Model):
    """Sample images for a disease (stored separately from reports)"""

    disease = models.ForeignKey(
        Disease,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(
        upload_to="diseases/samples/",
    )
    caption = models.CharField(max_length=200, blank=True)
    uploaded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "Disease Image"
        verbose_name_plural = "Disease Images"

    def __str__(self):
        return f"Sample image for {self.disease.name}"