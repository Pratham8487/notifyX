"""OTP API (PRD FR-4).

    POST /api/v1/otp/send/     create a challenge, email the code              202
    POST /api/v1/otp/verify/   check a code once                               200

The code is never in a response. Verification errors are 400 otp_invalid (with
attempts_remaining), otp_expired or otp_attempts_exceeded; send limits are 429 with
Retry-After; Redis down is 503. A challenge belongs to the client that created it: another
client gets otp_expired, as if it didn't exist.
"""

from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.otp import services
from apps.otp.serializers import (
    OtpSendSerializer,
    OtpSentSerializer,
    OtpVerifiedSerializer,
    OtpVerifySerializer,
)


class OtpSendView(APIView):
    throttle_scope = "otp_send"

    @extend_schema(request=OtpSendSerializer, responses={202: OtpSentSerializer})
    def post(self, request):
        payload = OtpSendSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        sent = services.send_otp(request.auth, **payload.validated_data)
        return Response(OtpSentSerializer(sent).data, status=status.HTTP_202_ACCEPTED)


class OtpVerifyView(APIView):
    throttle_scope = "otp_verify"

    @extend_schema(request=OtpVerifySerializer, responses={200: OtpVerifiedSerializer})
    def post(self, request):
        payload = OtpVerifySerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        services.verify_otp(request.auth, **payload.validated_data)
        return Response(OtpVerifiedSerializer({"verified": True}).data)
