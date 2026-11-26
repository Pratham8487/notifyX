from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from apps.clients.services import create_client


class Command(BaseCommand):
    help = "Create an API client and print its API key once (NotifyX keeps only a hash)."

    def add_arguments(self, parser):
        parser.add_argument("name", help="Unique client name, e.g. demo-shop")
        parser.add_argument(
            "--from-email",
            default="",
            help="Verified sender address for this client (default: DEFAULT_FROM_EMAIL)",
        )

    def handle(self, *args, name, from_email, **options):
        try:
            client, raw_key = create_client(name, from_email=from_email)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc

        self.stdout.write(f"Created API client '{client.name}' ({client.id}).")
        self.stdout.write(
            self.style.WARNING("API key (shown once; store it now, it cannot be shown again):")
        )
        self.stdout.write(raw_key)
