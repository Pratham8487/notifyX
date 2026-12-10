from django.contrib import admin, messages

from apps.notifications import services
from apps.notifications.models import DeadLetter, Notification, NotificationAttempt, OutboxEvent


class ViewOnlyAdmin(admin.ModelAdmin):
    """Nothing here is created, edited or deleted by hand."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Notification)
class NotificationAdmin(ViewOnlyAdmin):
    """View-only: notifications are created through the API, and their status changes only
    through services.transition()."""

    list_display = ("id", "api_client", "template", "status", "kind", "priority", "created_at")
    list_filter = ("status", "kind", "priority")
    search_fields = ("=recipient", "api_client__name")
    list_select_related = ("api_client", "template")
    ordering = ("-created_at",)


@admin.register(NotificationAttempt)
class NotificationAttemptAdmin(ViewOnlyAdmin):
    """Every send attempt and how it ended (PRD FR-6.5)."""

    list_display = (
        "notification_id",
        "attempt_number",
        "provider",
        "outcome",
        "error_code",
        "duration_ms",
        "started_at",
    )
    list_filter = ("outcome", "provider")
    search_fields = ("=notification__id", "error_code")
    ordering = ("-started_at",)


@admin.register(OutboxEvent)
class OutboxEventAdmin(ViewOnlyAdmin):
    """Tasks waiting for the broker, and those already published (pruned after a week)."""

    list_display = (
        "id",
        "aggregate_id",
        "task_name",
        "queue",
        "available_at",
        "published_at",
        "publish_attempts",
        "last_error",
    )
    list_filter = ("queue", ("published_at", admin.EmptyFieldListFilter))
    search_fields = ("=aggregate_id",)
    ordering = ("-id",)


@admin.register(DeadLetter)
class DeadLetterAdmin(ViewOnlyAdmin):
    """Notifications that failed for good after retries or on an unexpected error
    (PRD FR-6.3). View-only, except for the replay action."""

    list_display = (
        "notification_id",
        "reason",
        "notification_status",
        "notification_kind",
        "last_error",
        "replay_count",
        "last_replayed_at",
        "created_at",
    )
    list_filter = ("reason", "notification__status", "notification__kind")
    search_fields = ("=notification__id", "last_error")
    list_select_related = ("notification",)
    ordering = ("-created_at",)
    actions = ("replay",)

    @admin.display(description="Status", ordering="notification__status")
    def notification_status(self, obj):
        return obj.notification.status

    @admin.display(description="Kind", ordering="notification__kind")
    def notification_kind(self, obj):
        return obj.notification.kind

    @admin.action(description="Replay selected dead letters (send again)")
    def replay(self, request, queryset):
        """Same as `manage.py replay_dead_letters`: OTPs and notifications that are no longer
        FAILED are skipped."""
        selected = list(queryset.values_list("pk", flat=True))
        replayed = sum(services.replay_dead_letter(pk) for pk in selected)
        skipped = len(selected) - replayed
        self.message_user(request, f"Replayed {replayed} dead letter(s).")
        if skipped:
            self.message_user(
                request,
                f"Skipped {skipped}: an OTP, or no longer FAILED (already replayed).",
                level=messages.WARNING,
            )
