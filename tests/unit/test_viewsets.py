"""ClientScopedViewSet: each client sees only its own rows; others are a 404."""

import pytest
from rest_framework import mixins, serializers
from rest_framework.permissions import AllowAny
from rest_framework.test import APIRequestFactory, force_authenticate

from apps.core.viewsets import ClientScopedViewSet
from tests.testapp.models import Record


class RecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = Record
        fields = ["id", "name"]


class RecordViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, ClientScopedViewSet):
    queryset = Record.objects.all()
    serializer_class = RecordSerializer
    authentication_classes = []  # request.auth is forced per test
    permission_classes = [AllowAny]


def call(action: str, client: str | None, **kwargs):
    """Call the viewset as `client` (what request.auth will be after task 1.4's auth)."""
    request = APIRequestFactory().get("/records/")
    request.request_id = "req-1"
    if client is not None:
        force_authenticate(request, token=client)
    view = RecordViewSet.as_view({"get": action})
    response = view(request, **kwargs)
    response.render()
    return response


@pytest.fixture
def records(db):
    return {
        "a1": Record.objects.create(api_client="client-a", name="a1"),
        "a2": Record.objects.create(api_client="client-a", name="a2"),
        "b1": Record.objects.create(api_client="client-b", name="b1"),
    }


def test_list_shows_only_the_callers_rows(records):
    response = call("list", "client-a")
    assert response.status_code == 200
    assert sorted(item["name"] for item in response.data["results"]) == ["a1", "a2"]


def test_retrieve_own_row(records):
    response = call("retrieve", "client-a", pk=records["a1"].pk)
    assert response.status_code == 200
    assert response.data["name"] == "a1"


def test_another_clients_row_is_404_not_403(records):
    response = call("retrieve", "client-a", pk=records["b1"].pk)
    assert response.status_code == 404
    assert response.data["error"]["code"] == "not_found"
    assert "b1" not in response.content.decode()


def test_no_client_sees_nothing(records):
    response = call("list", None)
    assert response.status_code == 200
    assert response.data["results"] == []
