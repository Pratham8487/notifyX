from django.apps import AppConfig


class ProvidersConfig(AppConfig):
    """Email providers: the only code that talks to an email server (architecture.md D9).

    Console, SMTP and fake providers. Amazon SES is deferred (phases.md task 4.5); the
    ProviderEvent model and the SES webhook are planned for Phase 5.
    """

    name = "apps.providers"
    label = "providers"
