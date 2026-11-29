from django.urls import path

from . import views

app_name = "knowledge"

urlpatterns = [
    path("", views.disease_list, name="disease_list"),
    path("create/", views.disease_create, name="disease_create"),
    path("<str:disease_name>/", views.disease_detail, name="disease_detail"),
]