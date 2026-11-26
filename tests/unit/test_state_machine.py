"""The notification state machine (architecture.md §6, PRD FR-2.6).

The expected table below is written out independently of apps.notifications.enums, from the
architecture document, so a wrong edit to the implementation fails here.
"""

import datetime as dt
import itertools
import uuid

import pytest
from django.db.models import F

from apps.core.exceptions import InvalidTransition
from apps.notifications.enums import Kind, Priority, Status, can_transition
from apps.notifications.models import Notification
from apps.notifications.services import transition
from tests.factories import NotificationFactory

STATUSES = [
    "PENDING",
    "QUEUED",
    "PROCESSING",
    "SENT",
    "DELIVERED",
    "BOUNCED",
    "FAILED",
    "CANCELLED",
]

ALLOWED = {
    ("PENDING", "QUEUED"),  # published to the broker
    ("PENDING", "CANCELLED"),  # OTP superseded
    ("QUEUED", "PROCESSING"),  # worker claimed
    ("QUEUED", "CANCELLED"),  # OTP expired or superseded
    ("PROCESSING", "PROCESSING"),  # lease expired, redelivered task reclaims
    ("PROCESSING", "QUEUED"),  # transient error, retry scheduled
    ("PROCESSING", "SENT"),  # provider accepted
    ("PROCESSING", "FAILED"),  # permanent error or retries exhausted
    ("PROCESSING", "CANCELLED"),  # OTP expired before send
    ("PROCESSING", "DELIVERED"),  # worker crashed after the provider accepted
    ("PROCESSING", "BOUNCED"),  # same, then a permanent bounce
    ("SENT", "DELIVERED"),
    ("SENT", "BOUNCED"),
    ("DELIVERED", "BOUNCED"),  # late permanent bounce
    ("FAILED", "PENDING"),  # operator replay
}

ALL_PAIRS = list(itertools.product(STATUSES, STATUSES))
ALLOWED_PAIRS = sorted(ALLOWED)
FORBIDDEN_PAIRS = [pair for pair in ALL_PAIRS if pair not in ALLOWED]

TIMESTAMP_OF = {
    "QUEUED": "queued_at",
    "PROCESSING": "processing_started_at",
    "SENT": "sent_at",
    "FAILED": "failed_at",
}
LIFECYCLE_FIELDS = ["queued_at", "processing_started_at", "sent_at", "failed_at"]


def pair_id(pair: tuple[str, str]) -> str:
    return f"{pair[0]}->{pair[1]}"


# --- the enums ---------------------------------------------------------------------------------


def test_statuses_are_the_architecture_statuses():
    assert sorted(Status.values) == sorted(STATUSES)


def test_kinds_and_priorities():
    assert sorted(Kind.values) == ["OTP", "STANDARD"]
    assert sorted(Priority.values) == ["HIGH", "LOW", "NORMAL"]


@pytest.mark.parametrize("pair", ALL_PAIRS, ids=pair_id)
def test_transition_table_matches_the_architecture(pair):
    assert can_transition(*pair) is (pair in ALLOWED)


@pytest.mark.parametrize("status", ["BOUNCED", "CANCELLED"])
def test_terminal_statuses_have_no_way_out(status):
    assert not any(can_transition(status, target) for target in STATUSES)


def test_can_transition_rejects_an_unknown_status():
    with pytest.raises(ValueError, match="NOPE"):
        can_transition("NOPE", "SENT")


# --- transition(): every allowed and forbidden pair against PostgreSQL -------------------------


@pytest.mark.django_db
@pytest.mark.parametrize("pair", ALLOWED_PAIRS, ids=pair_id)
def test_every_allowed_transition_updates_the_row(pair):
    source, target = pair
    notification = NotificationFactory(status=source)

    assert transition(notification.id, target, allowed_from=[source]) is True

    notification.refresh_from_db()
    assert notification.status == target


@pytest.mark.django_db
@pytest.mark.parametrize("pair", FORBIDDEN_PAIRS, ids=pair_id)
def test_every_forbidden_transition_raises_and_changes_nothing(pair):
    source, target = pair
    notification = NotificationFactory(status=source)

    with pytest.raises(InvalidTransition):
        transition(notification.id, target, allowed_from=[source])

    notification.refresh_from_db()
    assert notification.status == source


# --- transition(): conditional UPDATE semantics ------------------------------------------------


@pytest.mark.django_db
def test_a_row_in_another_status_is_a_no_op():
    """Allowed by the table, but the row has already moved on: zero rows, no change."""
    notification = NotificationFactory(status=Status.SENT)

    assert transition(notification.id, Status.PROCESSING, allowed_from=[Status.QUEUED]) is False

    notification.refresh_from_db()
    assert notification.status == Status.SENT
    assert notification.processing_started_at is None


@pytest.mark.django_db
def test_running_the_same_transition_twice_changes_the_row_once():
    notification = NotificationFactory(status=Status.QUEUED)

    first = transition(notification.id, Status.PROCESSING, allowed_from=[Status.QUEUED])
    second = transition(notification.id, Status.PROCESSING, allowed_from=[Status.QUEUED])

    assert (first, second) == (True, False)


@pytest.mark.django_db
def test_an_unknown_notification_is_a_no_op():
    assert transition(uuid.uuid4(), Status.QUEUED, allowed_from=[Status.PENDING]) is False


@pytest.mark.django_db
def test_several_allowed_sources():
    notification = NotificationFactory(status=Status.PROCESSING)

    changed = transition(
        notification.id, Status.DELIVERED, allowed_from=[Status.SENT, Status.PROCESSING]
    )

    assert changed is True


@pytest.mark.django_db
def test_one_forbidden_source_rejects_the_whole_call():
    notification = NotificationFactory(status=Status.SENT)

    with pytest.raises(InvalidTransition, match="PENDING"):
        transition(notification.id, Status.DELIVERED, allowed_from=[Status.SENT, Status.PENDING])

    notification.refresh_from_db()
    assert notification.status == Status.SENT


@pytest.mark.django_db
def test_no_allowed_sources_is_an_invalid_transition():
    notification = NotificationFactory()
    with pytest.raises(InvalidTransition):
        transition(notification.id, Status.QUEUED, allowed_from=[])


@pytest.mark.django_db
def test_plain_strings_are_accepted():
    notification = NotificationFactory()
    assert transition(notification.id, "QUEUED", allowed_from=["PENDING"]) is True


@pytest.mark.django_db
def test_an_unknown_target_status_is_rejected():
    notification = NotificationFactory()
    with pytest.raises(ValueError, match="DONE"):
        transition(notification.id, "DONE", allowed_from=["PENDING"])


# --- transition(): timestamps and extra fields ------------------------------------------------


@pytest.mark.django_db
@pytest.mark.parametrize(("target", "field"), TIMESTAMP_OF.items())
def test_the_lifecycle_timestamp_comes_from_the_database_clock(target, field, mocker):
    """Host time is frozen in the past: a timestamp from the database clock ignores that."""
    source = {"QUEUED": "PENDING", "PROCESSING": "QUEUED"}.get(target, "PROCESSING")
    notification = NotificationFactory(status=source)
    host_past = dt.datetime(2000, 1, 1, tzinfo=dt.UTC)
    mocker.patch("django.utils.timezone.now", return_value=host_past)

    transition(notification.id, target, allowed_from=[source])

    notification.refresh_from_db()
    stamped = getattr(notification, field)
    assert stamped is not None
    assert stamped >= notification.created_at
    assert notification.updated_at >= notification.created_at
    others = [getattr(notification, name) for name in LIFECYCLE_FIELDS if name != field]
    assert others == [None] * len(others)


@pytest.mark.django_db
def test_statuses_without_a_timestamp_column_only_change_the_status():
    notification = NotificationFactory(status=Status.PENDING)

    transition(notification.id, Status.CANCELLED, allowed_from=[Status.PENDING])

    notification.refresh_from_db()
    assert notification.status == Status.CANCELLED
    assert [getattr(notification, name) for name in LIFECYCLE_FIELDS] == [None] * 4


@pytest.mark.django_db
def test_extra_fields_are_written_in_the_same_update():
    notification = NotificationFactory(status=Status.PROCESSING, attempt_count=1)

    transition(
        notification.id,
        Status.SENT,
        allowed_from=[Status.PROCESSING],
        provider_message_id="0100018c-abc",
        attempt_count=F("attempt_count") + 1,
    )

    notification.refresh_from_db()
    assert notification.provider_message_id == "0100018c-abc"
    assert notification.attempt_count == 2


@pytest.mark.django_db
def test_extra_fields_are_not_written_when_the_transition_is_a_no_op():
    notification = NotificationFactory(status=Status.SENT)

    transition(
        notification.id, Status.FAILED, allowed_from=[Status.PROCESSING], last_error_code="X"
    )

    notification.refresh_from_db()
    assert notification.last_error_code == ""


@pytest.mark.django_db
@pytest.mark.parametrize("field", ["status", "sent_at"])
def test_status_and_its_timestamp_cannot_be_passed_as_extra_fields(field):
    notification = NotificationFactory(status=Status.PROCESSING)

    with pytest.raises(TypeError, match=field):
        transition(notification.id, Status.SENT, allowed_from=[Status.PROCESSING], **{field: None})

    assert Notification.objects.get(pk=notification.pk).status == Status.PROCESSING
