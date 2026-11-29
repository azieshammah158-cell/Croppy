from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile


@receiver(post_save, sender=get_user_model())
def create_user_profile(sender, instance, created, **kwargs):
    """Ensure every user always has a Profile so role checks never crash."""
    if created:
        Profile.objects.get_or_create(user=instance)
        # Drop any reverse-relation cache so role changes are read fresh.
        instance._state.fields_cache.pop("profile", None)
