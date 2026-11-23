"""Abstract base models. They create no tables; concrete models inherit their fields."""

import uuid

from django.db import models
from django.db.models.functions import Now


class UUIDModel(models.Model):
    """A random UUID primary key, safe to show to clients (rules.md §5: no sequential IDs)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    class Meta:
        abstract = True


class TimeStampedModel(models.Model):
    """created_at comes from the database clock; updated_at is set on every save.

    db_default=Now() puts the default in PostgreSQL itself, so every row (even one inserted
    outside Django) gets a timestamp from one clock, like the lifecycle timestamps
    (architecture.md, state machine implementation rule).
    """

    created_at = models.DateTimeField(db_default=Now(), editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True
