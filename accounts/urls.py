from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("register/farmer/", views.RegisterView.as_view(), name="register_farmer"),
    path("register/agronomist/", views.RegisterView.as_view(), name="register_agronomist"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", views.logout_view, name="logout"),
    path("profile/", views.profile_view, name="profile"),
    path("password-change/", views.password_change_view, name="password_change"),
]