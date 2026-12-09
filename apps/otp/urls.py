"""OTP API routes, mounted at /api/v1/otp/ by config/urls.py."""

from django.urls import path

from apps.otp.views import OtpSendView, OtpVerifyView

app_name = "otp"

urlpatterns = [
    path("send/", OtpSendView.as_view(), name="send"),
    path("verify/", OtpVerifyView.as_view(), name="verify"),
]
