"""Notification API (PRD FR-2.1, 2.2, 2.4, 2.5).

    POST /api/v1/notifications/        validate, test-render, store, queue         202
    GET  /api/v1/notifications/        my notifications, newest first, filtered    200
    GET  /api/v1/notifications/{id}/   one notification's status                   200

POST answers before the email goes out: the 202 carries the status at that moment, normally
QUEUED (a fast worker may already have moved it on), and a Celery worker sends it
(services.publish, tasks.py). GET shows the result later: SENT, or FAILED with the reason in
last_error_code.

Every query is scoped to the calling client (ClientScopedViewSet), so another client's
notification is a 404. Notifications are never edited or deleted through the API.
"""

from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.response import Response

from apps.core.viewsets import ClientScopedViewSet
from apps.notifications import services
from apps.notifications.filters import NotificationFilter
from apps.notifications.models import Notification
from apps.notifications.serializers import (
    NotificationAcceptedSerializer,
    NotificationCreateSerializer,
    NotificationSerializer,
)


class NotificationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, ClientScopedViewSet):
    queryset = Notification.objects.select_related("template")
    serializer_class = NotificationSerializer
    filterset_class = NotificationFilter
    http_method_names = ["get", "post", "head", "options"]  # no PUT, PATCH or DELETE
    throttle_scope = "notifications"  # per-client rate limit (PRD FR-1.6)

    @extend_schema(
        request=NotificationCreateSerializer, responses={202: NotificationAcceptedSerializer}
    )
    def create(self, request):
        payload = NotificationCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        data = payload.validated_data
        notification = services.create_notification(
            request.auth,
            recipient=data["recipient"],
            template_name=data["template"],
            context=data["context"],
            priority=data["priority"],
        )
        # create_notification() has queued it already (on_commit runs at once here).
        notification.refresh_from_db(fields=["status"])
        return Response(
            NotificationAcceptedSerializer(notification).data, status=status.HTTP_202_ACCEPTED
        )
