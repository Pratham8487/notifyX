"""UUIDModel and TimeStampedModel, tested through the test-only Record model."""

import uuid
from datetime import datetime

import pytest
from django.db import connection

from apps.core.models import TimeStampedModel, UUIDModel
from tests.testapp.models import Record


def test_base_models_are_abstract():
    assert UUIDModel._meta.abstract
    assert TimeStampedModel._meta.abstract


@pytest.mark.django_db
def test_primary_key_is_a_random_uuid():
    first = Record.objects.create(api_client="a", name="first")
    second = Record.objects.create(api_client="a", name="second")
    assert isinstance(first.pk, uuid.UUID)
    assert first.pk != second.pk


@pytest.mark.django_db
def test_created_at_is_available_right_after_create():
    record = Record.objects.create(api_client="a", name="x")
    assert isinstance(record.created_at, datetime)
    assert record.created_at.tzinfo is not None


@pytest.mark.django_db
def test_created_at_is_filled_by_the_database_clock():
    """An INSERT that omits created_at still gets a value: the default lives in PostgreSQL."""
    table = Record._meta.db_table
    record_id = uuid.uuid4()
    with connection.cursor() as cursor:
        cursor.execute(
            f"INSERT INTO {table} (id, api_client, name, updated_at) "  # noqa: S608 - fixed table name
            "VALUES (%s, 'a', 'raw', statement_timestamp())",
            [record_id],
        )
    assert Record.objects.get(pk=record_id).created_at is not None


@pytest.mark.django_db
def test_updated_at_moves_forward_on_save():
    record = Record.objects.create(api_client="a", name="before")
    first_updated_at = record.updated_at

    record.name = "after"
    record.save()

    assert record.updated_at > first_updated_at
