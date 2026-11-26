from django.apps import AppConfig


class EmailTemplatesConfig(AppConfig):
    """Versioned, client-owned email templates rendered in a Jinja2 sandbox.

    Named email_templates, not templates, to avoid confusion with Django's templates/
    directories and template loaders (architecture.md decision D11).
    """

    name = "apps.email_templates"
    label = "email_templates"
    verbose_name = "Email templates"
