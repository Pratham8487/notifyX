from django.db import models
from django.db.models import Exists, OuterRef, Q

from apps.core.models import TimeStampedModel, UUIDModel


class EmailTemplateQuerySet(models.QuerySet):
    def latest_active(self) -> EmailTemplateQuerySet:
        """Only the newest active version of each (client, name)."""
        newer = EmailTemplate.objects.filter(
            api_client=OuterRef("api_client"),
            name=OuterRef("name"),
            is_active=True,
            version__gt=OuterRef("version"),
        )
        return self.filter(is_active=True).exclude(Exists(newer))


class EmailTemplate(UUIDModel, TimeStampedModel):
    """One immutable version of a client's email template (architecture.md §7, PRD FR-3).

    An update never edits a row: it inserts version n+1 (services.create_version), so every
    notification can point at the exact version it was rendered from. Subject and bodies are
    Jinja2 source, rendered only through apps.email_templates.rendering.
    """

    # NULL = system template, visible to all clients (seeded in Phase 3).
    api_client = models.ForeignKey(
        "clients.APIClient",
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="email_templates",
    )
    name = models.SlugField(max_length=100)
    version = models.PositiveIntegerField(default=1)
    subject = models.CharField(max_length=998)  # RFC 5322 line limit
    html_body = models.TextField(blank=True, default="")
    text_body = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    objects = EmailTemplateQuerySet.as_manager()

    class Meta:
        ordering = ["name", "-version"]
        constraints = [
            models.UniqueConstraint(
                fields=["api_client", "name", "version"],
                nulls_distinct=False,  # system templates (NULL client) are unique too
                name="email_template_unique_version",
            ),
            models.CheckConstraint(
                condition=~Q(html_body="") | ~Q(text_body=""),
                name="email_template_has_a_body",
            ),
            models.CheckConstraint(
                condition=Q(version__gte=1), name="email_template_version_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} v{self.version}"
