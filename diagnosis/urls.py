from django.urls import path

from . import views

app_name = "diagnosis"

urlpatterns = [
    # API endpoint
    path(
        "diagnose/",
        views.diagnose,
        name="diagnose_api",
    ),
    # Legacy function-based view
    path(
        "legacy/",
        views.diagnose_legacy,
        name="diagnose_legacy",
    ),
]