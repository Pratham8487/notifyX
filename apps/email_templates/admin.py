from django.contrib import admin

from apps.email_templates.models import EmailTemplate


@admin.register(EmailTemplate)
class EmailTemplateAdmin(admin.ModelAdmin):
    """View-only: template versions are immutable and are created through the API."""

    list_display = ("name", "version", "api_client", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "api_client__name")
    ordering = ("api_client__name", "name", "-version")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
