from django.contrib import admin

from apps.notifications.models import Notification


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    """View-only: notifications are created through the API, and their status changes only
    through services.transition()."""

    list_display = ("id", "api_client", "template", "status", "kind", "priority", "created_at")
    list_filter = ("status", "kind", "priority")
    search_fields = ("=recipient", "api_client__name")
    list_select_related = ("api_client", "template")
    ordering = ("-created_at",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
