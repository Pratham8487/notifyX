from django.apps import AppConfig


class ProvidersConfig(AppConfig):
    """Email providers: the only code that talks to an email server (architecture.md D9).

    Phase 1: console, SMTP and fake providers. SES arrives in Phase 4; the ProviderEvent model
    and the SES webhook in Phase 5.
    """

    name = "apps.providers"
    label = "providers"
