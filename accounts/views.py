from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.forms import UserCreationForm, AuthenticationForm
from django.contrib import messages
from django.shortcuts import render, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, FormView
from django.contrib.auth.forms import PasswordChangeForm
from django.contrib.auth.views import PasswordChangeView
from django.contrib.auth.decorators import login_required, user_passes_test
from django.utils.decorators import method_decorator
from django.contrib.messages.views import SuccessMessageMixin


class RoleRequiredMixin:
    """Mixin to restrict views by user role."""

    accepted_roles = ["farmer", "agronomist", "admin"]

    def dispatch(self, request, *args, **kwargs):
        profile = getattr(request, "user", None)
        if profile is not None:
            profile = getattr(profile, "profile", None)
            if profile is not None and profile.role in self.accepted_roles:
                return super().dispatch(request, *args, **kwargs)
        # Not authorized - show error or redirect
        messages.error(request, "You don't have permission to access this page.")
        return redirect("accounts:login")


class FarmerRequiredMixin(RoleRequiredMixin):
    accepted_roles = ["farmer"]


class AgronomistRequiredMixin(RoleRequiredMixin):
    accepted_roles = ["agronomist"]


class AdminRequiredMixin(RoleRequiredMixin):
    accepted_roles = ["admin"]


class RegisterView(SuccessMessageMixin, CreateView):
    """Farmer/agronomist registration form."""

    form_class = UserCreationForm
    template_name = "accounts/register.html"
    success_url = reverse_lazy("accounts:login")
    success_message = "Account created successfully. You can now log in."

    def form_valid(self, form):
        # Set the role based on which register page was used
        url_name = self.request.resolver_match.url_name
        role = "agronomist" if url_name == "register_agronomist" else "farmer"
        response = super().form_valid(form)
        # The post_save signal creates the profile; make sure the role is right.
        from accounts.models import Profile
        profile, _ = Profile.objects.get_or_create(user=form.instance)
        if profile.role != role:
            profile.role = role
            profile.save(update_fields=["role"])
        return response


class LoginView(FormView):
    """Login view."""

    form_class = AuthenticationForm
    template_name = "accounts/login.html"
    success_url = reverse_lazy("dashboard:index")

    def form_valid(self, form):
        username = form.cleaned_data.get("username")
        password = form.cleaned_data.get("password")
        user = authenticate(self.request, username=username, password=password)
        if user is not None:
            login(self.request, user)
        else:
            messages.error(self.request, "Invalid username or password.")
        return super().form_valid(form)


@login_required
def logout_view(request):
    """Logout and redirect to login."""
    logout(request)
    messages.info(request, "You have been logged out.")
    return redirect("accounts:login")


@login_required
def profile_view(request):
    """Display user profile."""
    profile = request.user.profile
    return render(request, "accounts/profile.html", {"profile": profile})


@login_required
def password_change_view(request):
    """Change password."""
    if request.method == "POST":
        form = PasswordChangeForm(user=request.user, data=request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Your password was successfully updated.")
            return redirect("accounts:profile")
    else:
        form = PasswordChangeForm(user=request.user)
    return render(request, "accounts/password_change.html", {"form": form})