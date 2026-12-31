from django.urls import path

from .api import LoginView, LogoutView, MeEndpoint

urlpatterns = [
    path("login", LoginView.as_view(), name="login"),
    path("logout", LogoutView.as_view(), name="logout"),
    path("me", MeEndpoint.as_view(), name="me"),
]
