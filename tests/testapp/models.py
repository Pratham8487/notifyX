from django.db import models

from apps.core.models import TimeStampedModel, UUIDModel


class Record(UUIDModel, TimeStampedModel):
    """A minimal client-owned row. `api_client` becomes a ForeignKey on real models (1.4+)."""

    api_client = models.CharField(max_length=50)
    name = models.CharField(max_length=50)

    def __str__(self) -> str:
        return self.name
