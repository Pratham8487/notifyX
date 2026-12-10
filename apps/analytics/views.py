"""Analytics API (PRD FR-8.1).

    GET /api/v1/analytics/?created_after=<time>&created_before=<time>          200

A summary of the calling client's notifications created in the range (default: the last 7
days; at most 31 days): counts by status and kind, sent and failed rates, average and p95
queue wait and end-to-end time by kind, retries and dead letters. Only the caller's own
notifications are counted. An invalid range is 400 validation_error.
"""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.analytics import services
from apps.analytics.serializers import AnalyticsQuerySerializer, AnalyticsSerializer


class AnalyticsView(APIView):
    throttle_scope = "analytics"  # per-client rate limit (PRD FR-1.6)

    @extend_schema(parameters=[AnalyticsQuerySerializer], responses={200: AnalyticsSerializer})
    def get(self, request):
        query = AnalyticsQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        summary = services.summary(
            request.auth,
            start=query.validated_data["created_after"],
            end=query.validated_data["created_before"],
        )
        return Response(AnalyticsSerializer(summary).data)
