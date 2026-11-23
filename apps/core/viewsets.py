"""Tenant isolation: the base class for every client-facing viewset (rules.md §4)."""

from rest_framework import viewsets


class ClientScopedViewSet(viewsets.GenericViewSet):
    """Limits every query to rows owned by the calling client (`request.auth`).

    Another client's row is simply not in the queryset, so asking for it gives 404, never 403
    (PRD FR-1.4): nothing reveals that it exists. With no authenticated client, the queryset
    is empty. Subclasses set `queryset` and, if their owner field is named differently,
    `client_field`.
    """

    client_field = "api_client"

    def get_queryset(self):
        queryset = super().get_queryset()
        client = self.request.auth
        if client is None:
            return queryset.none()
        return queryset.filter(**{self.client_field: client})
