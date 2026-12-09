"""Template API (PRD FR-3.1, FR-3.5).

    POST /api/v1/templates/          create version 1                       201
    GET  /api/v1/templates/          latest version of each of my templates 200
    GET  /api/v1/templates/{name}/   latest version of one template         200
    PUT  /api/v1/templates/{name}/   create version n+1                     201

Every query is scoped to the calling client (ClientScopedViewSet), so another client's
template is a 404.
"""

from drf_spectacular.utils import extend_schema
from rest_framework import mixins, status
from rest_framework.response import Response

from apps.core.viewsets import ClientScopedViewSet
from apps.email_templates import services
from apps.email_templates.models import EmailTemplate
from apps.email_templates.serializers import (
    EmailTemplateSerializer,
    TemplateContentSerializer,
    TemplateCreateSerializer,
)


class EmailTemplateViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, ClientScopedViewSet):
    queryset = EmailTemplate.objects.all()
    serializer_class = EmailTemplateSerializer
    lookup_field = "name"
    lookup_value_regex = r"[-a-zA-Z0-9_]+"
    http_method_names = ["get", "post", "put", "head", "options"]  # no PATCH, no DELETE
    throttle_scope = "templates"  # per-client rate limit (PRD FR-1.6)

    def get_queryset(self):
        return super().get_queryset().latest_active()

    @extend_schema(request=TemplateCreateSerializer, responses={201: EmailTemplateSerializer})
    def create(self, request):
        payload = TemplateCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        template = services.create_template(request.auth, **payload.validated_data)
        return Response(EmailTemplateSerializer(template).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=TemplateContentSerializer, responses={201: EmailTemplateSerializer})
    def update(self, request, name=None):
        payload = TemplateContentSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        template = services.create_version(request.auth, name=name, **payload.validated_data)
        return Response(EmailTemplateSerializer(template).data, status=status.HTTP_201_CREATED)
