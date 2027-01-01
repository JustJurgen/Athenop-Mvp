from django.urls import path

from .api import ChallengeCreate, DecodeQrImageView, VerifyView

urlpatterns = [
    path("verification-challenges", ChallengeCreate.as_view(), name="verification-challenges"),
    path("verify", VerifyView.as_view(), name="verify"),
    path("verification-challenges/decode", DecodeQrImageView.as_view(), name="decode-qr-image"),
]
