"""Notification API (PRD FR-2.1, 2.2, 2.4, 2.5).

    POST /api/v1/notifications/        validate, test-render, store, queue         202
                                       (200: a repeated Idempotency-Key; 409: reused with
                                       a different body)
    GET  /api/v1/notifications/        my notifications, newest first, filtered    200
    GET  /api/v1/notifications/{id}/   one notification's status and attempts      200

POST answers before the email goes out: the 202 carries the status at that moment, normally
QUEUED (a fast worker may already have moved it on; PENDING if the broker is down, and the
outbox relay queues it then), and a Celery worker sends it (outbox.py, tasks.py). GET shows
the result later: SENT, or FAILED with the reason in last_error_code.

A client that repeats a POST after a timeout sends the same `Idempotency-Key` header again:
the same body then answers 200 with the notification created the first time, and nothing is
sent twice (PRD FR-2.3).

Every query is scoped to the calling client (ClientScopedViewSet), so another client's
notification is a 404. Notifications are never edited or deleted through the API.
"""

from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import mixins, status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.core.viewsets import ClientScopedViewSet
from apps.notifications import services
from apps.notifications.filters import NotificationFilter
from apps.notifications.models import Notification
from apps.notifications.serializers import (
    IdempotencyKeySerializer,
    NotificationAcceptedSerializer,
    NotificationCreateSerializer,
    NotificationDetailSerializer,
    NotificationSerializer,
)

IDEMPOTENCY_HEADER = "Idempotency-Key"


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, ClientScopedViewSet):
    queryset = Notification.objects.select_related("template")
    serializer_class = NotificationSerializer
    filterset_class = NotificationFilter
    http_method_names = ["get", "post", "head", "options"]  # no PUT, PATCH or DELETE
    throttle_scope = "notifications"  # per-client rate limit (PRD FR-1.6)

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "retrieve":
            queryset = queryset.prefetch_related("attempts")  # one extra query, not one per row
        return queryset

    def get_serializer_class(self):
        if self.action == "retrieve":
            return NotificationDetailSerializer
        return super().get_serializer_class()

    @extend_schema(
        request=NotificationCreateSerializer,
        parameters=[
            OpenApiParameter(
                IDEMPOTENCY_HEADER,
                str,
                OpenApiParameter.HEADER,
                required=False,
                description=(
                    "Optional. Repeat the same value when retrying a request: the same body "
                    "returns the notification created the first time (200) instead of "
                    "creating another; a different body is refused (409)."
                ),
            )
        ],
        responses={
            202: NotificationAcceptedSerializer,
            200: OpenApiResponse(
                NotificationAcceptedSerializer,
                description="The notification this Idempotency-Key created before.",
            ),
            409: OpenApiResponse(
                description="The Idempotency-Key was already used with a different body."
            ),
        },
    )
    def create(self, request):
        payload = NotificationCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        notification, created = services.accept_notification(
            request.auth,
            recipient=data["recipient"],
            template_name=data["template"],
            context=data["context"],
            priority=data["priority"],
            idempotency_key=_idempotency_key(request),
        )
        if created:
            # Queued already unless the broker is down (on_commit runs at once here).
            notification.refresh_from_db(fields=["status"])
        return Response(
            NotificationAcceptedSerializer(notification).data,
            status=status.HTTP_202_ACCEPTED if created else status.HTTP_200_OK,
        )


def _idempotency_key(request) -> str | None:
    """The validated Idempotency-Key header, or None when the client sent none."""
    value = request.headers.get(IDEMPOTENCY_HEADER)
    if value is None:
        return None
    header = IdempotencyKeySerializer(data={"idempotency_key": value})
    if not header.is_valid():
        raise ValidationError({IDEMPOTENCY_HEADER: header.errors["idempotency_key"]})
    return header.validated_data["idempotency_key"]
