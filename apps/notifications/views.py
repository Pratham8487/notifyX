"""Notification API (PRD FR-2.1, 2.2, 2.4, 2.5).

    POST /api/v1/notifications/        validate, test-render, store, send          202
    GET  /api/v1/notifications/        my notifications, newest first, filtered    200
    GET  /api/v1/notifications/{id}/   one notification's status                   200

Phase 1 sends within the POST (services.send_now), so the 202 carries the real result,
SENT or FAILED; a failed send is still a 202, with the reason in last_error_code on GET.
From Phase 2 a worker sends and POST answers before the email goes out.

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
        services.send_now(notification.id)
        notification.refresh_from_db(fields=["status"])
        return Response(
            NotificationAcceptedSerializer(notification).data, status=status.HTTP_202_ACCEPTED
        )
