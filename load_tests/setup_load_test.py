"""Prepare the local stack for a Locust run (phases.md task 6.3).

Creates the client "load-test" and its template "load_test" (once), gives the client a new
API key and writes it to load_tests/.api_key, where locustfile.py reads it. The key is never
printed; the file is in .gitignore. Run it again whenever you want a fresh key:

    python load_tests/setup_load_test.py

Local development stack only: it refuses to run when DEBUG is off.
"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.development")

import django  # noqa: E402

django.setup()

from django.conf import settings  # noqa: E402

from apps.clients.models import APIClient  # noqa: E402
from apps.clients.services import create_client, rotate_key  # noqa: E402
from apps.core.exceptions import NotFound  # noqa: E402
from apps.email_templates.services import create_template, resolve  # noqa: E402

CLIENT_NAME = "load-test"
TEMPLATE_NAME = "load_test"
KEY_FILE = Path(__file__).resolve().parent / ".api_key"


def main() -> int:
    if not settings.DEBUG:
        sys.exit("Refusing to run: load tests are for the local development stack only.")

    client = APIClient.objects.filter(name=CLIENT_NAME).first()
    if client is None:
        client, raw_key = create_client(CLIENT_NAME)
    else:
        raw_key = rotate_key(client)

    try:
        resolve(client, TEMPLATE_NAME)
    except NotFound:
        create_template(
            client,
            name=TEMPLATE_NAME,
            subject="Load test {{ run }}",
            text_body="Load test message of run {{ run }}.",
        )

    KEY_FILE.write_text(raw_key, encoding="utf-8")
    print(f"Client '{CLIENT_NAME}' and template '{TEMPLATE_NAME}' are ready.")
    print("API key written to load_tests/.api_key (not shown, not in git).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
