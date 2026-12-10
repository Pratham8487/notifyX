from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_datetime

from apps.notifications.enums import DeadLetterReason, Kind, Status
from apps.notifications.models import DeadLetter
from apps.notifications.services import replay_dead_letter


class Command(BaseCommand):
    help = (
        "Send dead-lettered notifications again (PRD FR-6.3). Give at least one of --id, "
        "--reason, --since. OTP notifications are never replayed."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--id",
            action="append",
            dest="ids",
            default=[],
            metavar="NOTIFICATION_ID",
            help="Notification ID of a dead letter to replay; may be repeated.",
        )
        parser.add_argument(
            "--reason",
            type=str.upper,
            choices=DeadLetterReason.values,
            help="Only dead letters with this reason.",
        )
        parser.add_argument(
            "--since",
            help="Only dead letters created at or after this date or time (ISO-8601; "
            "without an offset it is read in TIME_ZONE).",
        )
        parser.add_argument(
            "--dry-run", action="store_true", help="List what would be replayed; change nothing."
        )

    def handle(self, *args, ids, reason, since, dry_run, **options):
        if not ids and not reason and not since:
            raise CommandError("Give at least one of --id, --reason or --since.")

        # Only notifications that are still FAILED: one already replayed is left alone.
        dead_letters = (
            DeadLetter.objects.filter(notification__status=Status.FAILED)
            .exclude(notification__kind=Kind.OTP)
            .order_by("created_at")
        )
        if ids:
            dead_letters = dead_letters.filter(notification_id__in=ids)
        if reason:
            dead_letters = dead_letters.filter(reason=reason)
        if since:
            dead_letters = dead_letters.filter(created_at__gte=_parse_since(since))

        replayed = 0
        for dead_letter in dead_letters.iterator():
            line = f"{dead_letter.notification_id}  {dead_letter.reason}  {dead_letter.last_error}"
            if dry_run:
                self.stdout.write(f"would replay  {line}")
                replayed += 1
            elif replay_dead_letter(dead_letter.pk):
                self.stdout.write(f"replayed      {line}")
                replayed += 1
        verb = "Would replay" if dry_run else "Replayed"
        self.stdout.write(self.style.SUCCESS(f"{verb} {replayed} dead letter(s)."))


def _parse_since(value: str) -> datetime:
    moment = parse_datetime(value)
    if moment is None:
        day = parse_date(value)
        if day is None:
            raise CommandError(f"--since: {value!r} is not an ISO-8601 date or time.")
        moment = datetime.combine(day, datetime.min.time())
    if timezone.is_naive(moment):
        moment = timezone.make_aware(moment)
    return moment
