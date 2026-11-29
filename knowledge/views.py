from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render

from .models import Disease


def disease_list(request):
    """List all diseases in the knowledge base."""
    diseases = Disease.objects.filter(is_active=True).order_by("name")
    return render(request, "knowledge/disease_list.html", {"diseases": diseases})


def disease_detail(request, disease_name):
    """Display details for a specific disease."""
    disease = get_object_or_404(Disease, name=disease_name)
    return render(
        request,
        "knowledge/disease_detail.html",
        {"disease": disease, "images": disease.images.all()},
    )


def disease_create(request):
    """Create a new disease entry (agronomists/admins only)."""
    from .forms import DiseaseForm

    profile = getattr(request.user, "profile", None)
    if profile is None or profile.role not in ("agronomist", "admin"):
        messages.error(request, "You don't have permission to add diseases.")
        return redirect("knowledge:disease_list")

    if request.method == "POST":
        form = DiseaseForm(request.POST, request.FILES)
        if form.is_valid():
            form.save()
            messages.success(request, "Disease added to the knowledge base.")
            return redirect("knowledge:disease_list")
    else:
        form = DiseaseForm()

    return render(request, "knowledge/disease_form.html", {"form": form})
