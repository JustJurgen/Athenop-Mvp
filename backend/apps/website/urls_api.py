from django.urls import path

from .views import config

urlpatterns = [path("", config, name="config")]
