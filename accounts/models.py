from django.contrib.auth import get_user_model
from django.db import models
from django.utils import timezone


def user_upload_path(instance, filename):
    """Upload path for user files: user_id/filename"""
    return f"uploads/user_{instance.user.id}/{filename}"


class Profile(models.Model):
    """Extended user profile with roles"""

    ROLE_CHOICES = [
        ("farmer", "Farmer"),
        ("agronomist", "Agronomist"),
        ("admin", "Admin"),
    ]

    user = models.OneToOneField(
        "auth.User", on_delete=models.CASCADE, related_name="profile"
    )
    role = models.CharField(max_length=20, choices=ROLE_CHOICES, default="farmer")
    phone = models.CharField(max_length=20, blank=True)
    address = models.CharField(max_length=255, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Profile"
        verbose_name_plural = "Profiles"

    def __str__(self):
        return f"{self.user.username} ({self.role})"


class FarmerPreferences(models.Model):
    """Preferences per farmer"""

    user = models.OneToOneField(
        "auth.User", on_delete=models.CASCADE, related_name="farmer_prefs"
    )
    preferred_units = models.CharField(
        max_length=10, default="metric"
    )
    notification_email = models.BooleanField(default=True)
    notification_sms = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Farmer Preferences"
        verbose_name_plural = "Farmer Preferences"

    def __str__(self):
        return f"Preferences for {self.user.username}"