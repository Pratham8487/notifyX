from django.db import models

from apps.core.models import TimeStampedModel, UUIDModel


class APIClient(UUIDModel, TimeStampedModel):
    """A client application (tenant) that calls NotifyX with an API key (architecture.md §7).

    Only the key's prefix (for lookup) and SHA-256 hash are stored; the key itself is shown
    once at creation or rotation (apps.clients.services).
    """

    name = models.CharField(max_length=100, unique=True)
    key_prefix = models.CharField(max_length=8, db_index=True)
    key_hash = models.CharField(max_length=64)
    # Verified sender identity. Empty means "use DEFAULT_FROM_EMAIL" (task 1.7).
    from_email = models.EmailField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    # Updated at most once per minute (services.touch_last_used).
    last_used_at = models.DateTimeField(null=True, blank=True)

    # ApiKeyAuthentication sets request.user (and request.auth) to the client, so DRF's
    # IsAuthenticated permission must see it as signed in.
    is_authenticated = True
    is_anonymous = False

    class Meta:
        verbose_name = "API client"
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name
