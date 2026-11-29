import json
import logging
import os

logger = logging.getLogger(__name__)

from datetime import datetime, timedelta

from django.contrib.auth import login
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib import auth
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import UploadedFile
from django.db import transaction
from django.http import JsonResponse, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy, reverse
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)
from django.contrib.auth.models import User
from django.utils import timezone
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from django.conf import settings


# ── Diagnosis API Endpoint ────────────────────────────────────────────

@api_view(["POST"])
@permission_classes([IsAuthenticated])
def diagnose(request):
    """POST /api/diagnose/

    Authenticated users can upload an image for disease diagnosis.
    Returns JSON with predicted disease, confidence, and recommended treatment.
    """
    from diagnosis.services import validate_and_process_image, run_diagnosis

    if request.method != "POST":
        return Response(
            {"error": "Method not allowed"}, status=status.HTTP_405_METHOD_NOT_ALLOWED
        )

    uploaded_file = request.FILES.get("image")
    if not uploaded_file:
        return Response(
            {"error": "No image uploaded"}, status=status.HTTP_400_BAD_REQUEST
        )

    # Validate the image
    image_path, error = validate_and_process_image(uploaded_file)
    if error:
        return Response({"error": error}, status=status.HTTP_400_BAD_REQUEST)

    # Get optional parameters (tolerate malformed client input)
    crop_planting_id = request.POST.get("crop_planting_id")
    symptoms_free_text = request.POST.get("symptoms_free_text", "")
    try:
        symptoms_checklist = json.loads(request.POST.get("symptoms_checklist") or "[]")
    except (TypeError, ValueError):
        symptoms_checklist = []
    if not isinstance(symptoms_checklist, list):
        symptoms_checklist = []
    try:
        severity = int(request.POST.get("severity", "3"))
    except (TypeError, ValueError):
        severity = 3
    severity = max(1, min(severity, 5))
    gps_lat = request.POST.get("gps_lat")
    gps_lng = request.POST.get("gps_lng")

    # Run diagnosis
    try:
        result = run_diagnosis(image_path)
    except Exception as e:
        logger.error(f"Diagnosis failed: {e}")
        result = {"disease_slug": "healthy", "confidence": 0.5, "raw": {"error": str(e)}}

    # Clean up temp image
    try:
        if image_path and os.path.exists(image_path):
            os.remove(image_path)
    except Exception:
        pass

    # Build response
    response_data = {
        "disease_slug": result.get("disease_slug", "healthy"),
        "confidence": result.get("confidence", 0.5),
        "recommended_treatment": get_treatment_recommendation(
            result.get("disease_slug", "healthy")
        ),
        "raw": result.get("raw", {}),
    }

    return Response(response_data, status=status.HTTP_200_OK)


def get_treatment_recommendation(disease_slug: str) -> str:
    """Get treatment recommendation for a disease slug.

    Look up from the TreatmentRecommendation model or knowledge base.
    """
    from reports.models import TreatmentRecommendation

    try:
        rec = TreatmentRecommendation.objects.filter(disease=disease_slug).first()
        if rec:
            return rec.treatment
    except Exception:
        pass

    # Fallback generic recommendations
    recommendations = {
        "early_blight": "Remove affected leaves and apply copper-based fungicide",
        "rust": "Apply sulfur spray and improve air circulation",
        "powdery_mildew": "Remove affected leaves and apply neem oil",
        "leaf_spot": "Remove affected leaves and apply fungicide containing chlorothalonil",
        "healthy": "No treatment needed - plant appears healthy",
    }
    return recommendations.get(disease_slug, "Consult local agricultural extension service")


# ── Legacy function-based views for diagnose ─────────────────────────

@require_http_methods(["POST"])
@login_required
def diagnose_legacy(request):
    """Legacy function-based view for diagnosis (non-API)."""

    from diagnosis.services import validate_and_process_image, run_diagnosis

    if "image" not in request.FILES:
        messages.error(request, "No image uploaded")
        return redirect("dashboard:index")

    uploaded_file = request.FILES["image"]

    # Validate image
    image_path, error = validate_and_process_image(uploaded_file)
    if error:
        messages.error(request, error)
        return redirect("dashboard:index")

    # Run diagnosis
    try:
        result = run_diagnosis(image_path)
    except Exception as e:
        logger.error(f"Diagnosis failed: {e}")
        result = {"disease_slug": "healthy", "confidence": 0.5, "raw": {"error": str(e)}}

    # Clean up temp image
    try:
        if image_path and os.path.exists(image_path):
            os.remove(image_path)
    except Exception:
        pass

    # Store result in session or pass to template
    disease_slug = result.get("disease_slug", "healthy")
    confidence = result.get("confidence", 0.5)

    return render(
        request,
        "reports/diagnosis_result.html",
        {
            "disease_slug": disease_slug,
            "confidence": confidence,
            "recommended_treatment": get_treatment_recommendation(disease_slug),
        },
    )