from django.urls import path

from .api import ChallengeCreate, VerifyView

urlpatterns = [
    path("verification-challenges", ChallengeCreate.as_view(), name="verification-challenges"),
    path("verify", VerifyView.as_view(), name="verify"),
]
