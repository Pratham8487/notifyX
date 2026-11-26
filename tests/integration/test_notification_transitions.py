"""transition() under real concurrency: the conditional UPDATE lets exactly one caller win.

This is what makes a duplicated task or a webhook racing a worker safe (rules.md golden
rule 6): each caller's UPDATE re-checks the status inside PostgreSQL, so no read-then-write
race exists.
"""

import threading

import pytest
from django.db import connection

from apps.notifications.enums import Status
from apps.notifications.models import Notification
from apps.notifications.services import transition
from tests.factories import NotificationFactory

THREADS = 8


@pytest.mark.django_db(transaction=True)
def test_only_one_concurrent_claim_wins():
    notification = NotificationFactory(status=Status.QUEUED)
    start = threading.Barrier(THREADS)
    results, errors = [], []

    def claim() -> None:
        try:
            start.wait()
            results.append(
                transition(notification.id, Status.PROCESSING, allowed_from=[Status.QUEUED])
            )
        except Exception as exc:  # recorded and asserted below, never swallowed
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=claim) for _ in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert errors == []
    assert sorted(results) == [False] * (THREADS - 1) + [True]
    assert Notification.objects.get(pk=notification.pk).status == Status.PROCESSING
