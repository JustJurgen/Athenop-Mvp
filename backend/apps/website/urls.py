from django.urls import path

from . import views

app_name = "website"

urlpatterns = [
    path("", views.home, name="home"),
    path("how-it-works/", views.how_it_works, name="how_it_works"),
    path("for-clinics/", views.for_clinics, name="for_clinics"),
    path("security-and-privacy/", views.security, name="security"),
    path("technology/", views.technology, name="technology"),
    path("investors-and-funding/", views.funding, name="funding"),
    path("about/", views.about, name="about"),
    path("about/enquiry", views.enquiry, name="enquiry"),
    path("demo/", views.demo, name="demo"),
    path("staff/enquiries/", views.enquiries, name="enquiries"),
]
