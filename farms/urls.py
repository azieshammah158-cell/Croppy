from django.urls import path

from . import views

app_name = "farms"

urlpatterns = [
    path("", views.farm_list, name="farm_list"),
    path("create/", views.FarmCreateView.as_view(), name="farm_create"),
    path("<int:farm_pk>/", views.FarmDetailView.as_view(), name="farm_detail"),
    path("<int:farm_pk>/edit/", views.FarmUpdateView.as_view(), name="farm_edit"),
    path("<int:farm_pk>/delete/", views.FarmDeleteView.as_view(), name="farm_delete"),
    path("<int:farm_pk>/field/create/", views.FieldCreateView.as_view(), name="field_create"),
    path("field/<int:field_pk>/", views.field_detail, name="field_detail"),
    path("field/<int:field_pk>/edit/", views.FieldUpdateView.as_view(), name="field_edit"),
    path("field/<int:field_pk>/delete/", views.FieldDeleteView.as_view(), name="field_delete"),
    path("field/<int:field_pk>/crop/create/", views.CropCreateView.as_view(), name="crop_create"),
    path("field/<int:field_pk>/crop/<int:crop_pk>/", views.crop_detail, name="crop_detail"),
    path("field/<int:field_pk>/crop/<int:crop_pk>/edit/", views.CropUpdateView.as_view(), name="crop_edit"),
    path("field/<int:field_pk>/crop/<int:crop_pk>/delete/", views.CropDeleteView.as_view(), name="crop_delete"),
]