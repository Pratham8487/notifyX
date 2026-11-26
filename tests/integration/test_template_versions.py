"""Concurrent PUTs on one template get distinct version numbers (real transactions)."""

import threading

import pytest
from django.db import connection

from apps.email_templates.services import create_template, create_version


@pytest.mark.django_db(transaction=True)
def test_concurrent_new_versions_get_distinct_numbers(client_app):
    create_template(client_app, name="welcome", subject="v1", text_body="v1")
    start = threading.Barrier(2)
    versions, errors = [], []

    def put_new_version(label: str) -> None:
        try:
            start.wait()
            template = create_version(client_app, name="welcome", subject=label, text_body=label)
            versions.append(template.version)
        except Exception as exc:  # recorded and asserted below, never swallowed
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=put_new_version, args=(f"t{n}",)) for n in (1, 2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    assert sorted(versions) == [2, 3]
