from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.db.models import Q
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse, reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.generic import (
    CreateView,
    DeleteView,
    DetailView,
    ListView,
    UpdateView,
)

from farms.models import Farm, Field, CropPlanting
from accounts.models import Profile
from farms.forms import FarmForm, FieldForm, CropPlantingForm


# ── Farm Views ────────────────────────────────────────────────────────

@login_required
def farm_list(request):
    """List all farms the user has access to."""
    user = request.user
    profile = user.profile

    if profile.role == "farmer":
        farms = Farm.objects.filter(owner=profile)
    else:
        # Agronomists and admins see all farms
        farms = Farm.objects.all()

    # Prefetch fields for each farm to avoid N+1
    farms = farms.prefetch_related("fields__plantings")

    return render(request, "farms/farm_list.html", {"farms": farms})


class FarmCreateView(LoginRequiredMixin, CreateView):
    """Farmer creates a new farm."""

    model = Farm
    form_class = FarmForm
    template_name = "farms/farm_form.html"

    def form_valid(self, form):
        form.instance.owner = self.request.user.profile
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("farms:farm_detail", args=[self.object.pk])


class FarmDetailView(LoginRequiredMixin, DetailView):
    """Display farm details."""

    model = Farm
    template_name = "farms/farm_detail.html"
    pk_url_kwarg = "farm_pk"

    def get_queryset(self):
        qs = super().get_queryset()
        profile = self.request.user.profile
        if profile.role in ("agronomist", "admin"):
            return qs
        return qs.filter(owner=profile)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        farm = self.object
        # Prefetch fields with plantings
        ctx["fields"] = farm.fields.prefetch_related(
            "plantings", "plantings__field"
        ).all()
        return ctx


class FarmUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    """Farmer can edit their own farms; agronomists/admins can edit any."""

    model = Farm
    form_class = FarmForm
    template_name = "farms/farm_form.html"
    pk_url_kwarg = "farm_pk"

    def test_func(self):
        farm = self.get_object()
        profile = self.request.user.profile
        # Owner can always edit; agronomists/admins can edit any
        if profile.role in ("agronomist", "admin"):
            return True
        return profile == farm.owner

    def get_success_url(self):
        return reverse("farms:farm_detail", args=[self.object.pk])


class FarmDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Farm
    template_name = "farms/farm_confirm_delete.html"
    success_url = reverse_lazy("farms:farm_list")
    pk_url_kwarg = "farm_pk"

    def test_func(self):
        farm = self.get_object()
        profile = self.request.user.profile
        # Only owner can delete
        return profile == farm.owner


# ── Field Views ───────────────────────────────────────────────────────

@login_required
def field_detail(request, field_pk):
    """Display field details."""

    field = get_object_or_404(Field.objects.select_related("farm__owner"), pk=field_pk)

    # Check permissions
    profile = request.user.profile
    if profile.role not in ("agronomist", "admin") and field.farm.owner != profile:
        messages.error(request, "You don't have access to this field.")
        raise Http404

    # Prefetch crop plantings
    ctx = {
        "field": field,
        "plantings": field.plantings.select_related("field").all(),
    }
    return render(request, "farms/field_detail.html", ctx)


class FieldCreateView(LoginRequiredMixin, CreateView):
    """Create a new field within a farm."""

    model = Field
    form_class = FieldForm
    template_name = "farms/field_form.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        # Get the farm from URL if available
        farm_pk = self.kwargs.get("farm_pk")
        if farm_pk:
            ctx["farm"] = get_object_or_404(Farm, pk=farm_pk)
        return ctx

    def form_valid(self, form):
        farm_pk = self.kwargs.get("farm_pk")
        profile = self.request.user.profile
        if farm_pk:
            farm = get_object_or_404(Farm, pk=farm_pk)
            if profile.role not in ("agronomist", "admin") and farm.owner != profile:
                raise Http404
            form.instance.farm = farm
        else:
            form.instance.farm = profile.farms.first()
        return super().form_valid(form)

    def get_success_url(self):
        return reverse("farms:field_detail", args=[self.object.pk])


class FieldUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Field
    form_class = FieldForm
    template_name = "farms/field_form.html"
    pk_url_kwarg = "field_pk"

    def test_func(self):
        field = self.get_object()
        profile = self.request.user.profile
        farm = field.farm
        if profile.role in ("agronomist", "admin"):
            return True
        return profile == farm.owner

    def get_success_url(self):
        return reverse("farms:field_detail", args=[self.object.pk])


class FieldDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Field
    template_name = "farms/field_confirm_delete.html"
    pk_url_kwarg = "field_pk"

    def test_func(self):
        field = self.get_object()
        profile = self.request.user.profile
        farm = field.farm
        if profile.role in ("agronomist", "admin"):
            return True
        return profile == farm.owner

    def get_success_url(self):
        field = self.get_object()
        return reverse("farms:farm_detail", args=[field.farm.pk])


# ── CropPlanting Views ────────────────────────────────────────────────

@login_required
def crop_detail(request, field_pk, crop_pk):
    """Display crop planting details."""

    field = get_object_or_404(Field.objects.select_related("farm__owner"), pk=field_pk)

    # Check permissions
    profile = request.user.profile
    if profile.role not in ("agronomist", "admin") and field.farm.owner != profile:
        messages.error(request, "You don't have access to this crop.")
        return redirect("farms:field_detail", field_pk=field.pk)

    crop = get_object_or_404(CropPlanting, pk=crop_pk, field=field)

    return render(
        request,
        "farms/crop_detail.html",
        {"crop": crop, "field": field},
    )


class CropCreateView(LoginRequiredMixin, CreateView):
    model = CropPlanting
    form_class = CropPlantingForm
    template_name = "farms/crop_form.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        farm_pk = self.kwargs.get("farm_pk")
        field_pk = self.kwargs.get("field_pk")
        if farm_pk and field_pk:
            ctx["field"] = get_object_or_404(Field, pk=field_pk)
        return ctx

    def form_valid(self, form):
        field_pk = self.kwargs.get("field_pk")
        field = get_object_or_404(Field.objects.select_related("farm"), pk=field_pk)
        profile = self.request.user.profile
        if profile.role not in ("agronomist", "admin") and field.farm.owner != profile:
            raise Http404
        form.instance.field = field
        return super().form_valid(form)

    def get_success_url(self):
        return reverse(
            "farms:crop_detail",
            args=[self.object.field_id, self.object.pk],
        )


class CropUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = CropPlanting
    form_class = CropPlantingForm
    template_name = "farms/crop_form.html"
    pk_url_kwarg = "crop_pk"

    def test_func(self):
        crop = self.get_object()
        profile = self.request.user.profile
        farm = crop.field.farm
        if profile.role in ("agronomist", "admin"):
            return True
        return profile == farm.owner

    def get_success_url(self):
        return reverse(
            "farms:crop_detail",
            args=[self.object.field_id, self.object.pk],
        )


class CropDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = CropPlanting
    template_name = "farms/crop_confirm_delete.html"
    pk_url_kwarg = "crop_pk"

    def test_func(self):
        crop = self.get_object()
        profile = self.request.user.profile
        farm = crop.field.farm
        if profile.role in ("agronomist", "admin"):
            return True
        return profile == farm.owner

    def get_success_url(self):
        field_pk = self.get_object().field_id
        return reverse("farms:field_detail", args=[field_pk])