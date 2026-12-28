from django.urls import path

from .views import HealthView, LoginView, MeView

urlpatterns = [
    path("health", HealthView.as_view(), name="health"),
    path("auth/login", LoginView.as_view(), name="auth-login"),
    path("me", MeView.as_view(), name="me"),
]
