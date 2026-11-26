from django.contrib import admin
from django.template.response import TemplateResponse
from django.urls import reverse
from django.utils.cache import add_never_cache_headers

from apps.clients.models import APIClient
from apps.clients.services import deactivate, rotate_key


@admin.register(APIClient)
class APIClientAdmin(admin.ModelAdmin):
    """Operators edit, deactivate and rotate clients here (PRD FR-1.5).

    Clients are created with `manage.py create_api_client` (it prints the key once) and are
    never deleted. The key hash is never shown.
    """

    list_display = ("name", "key_prefix", "is_active", "from_email", "last_used_at", "created_at")
    list_filter = ("is_active",)
    search_fields = ("name", "key_prefix")
    fields = (
        "id",
        "name",
        "from_email",
        "is_active",
        "key_prefix",
        "last_used_at",
        "created_at",
        "updated_at",
    )
    readonly_fields = ("id", "key_prefix", "last_used_at", "created_at", "updated_at")
    actions = ("deactivate_clients", "rotate_keys")

    def has_add_permission(self, request):
        return False  # use `python manage.py create_api_client`

    def has_delete_permission(self, request, obj=None):
        return False  # deactivate instead

    @admin.action(description="Deactivate selected clients")
    def deactivate_clients(self, request, queryset):
        clients = list(queryset)
        for client in clients:
            deactivate(client)
        self.message_user(request, f"Deactivated {len(clients)} client(s).")

    @admin.action(description="Rotate API keys of selected clients (shows the new keys once)")
    def rotate_keys(self, request, queryset):
        """Rotate, then show the new keys on a page that is never cached.

        The keys go straight into this one response. They are not put in the messages
        framework, which would store them in a cookie or the session.
        """
        rotated = [(client, rotate_key(client)) for client in queryset]
        context = {
            **self.admin_site.each_context(request),
            "title": "New API keys",
            "opts": self.model._meta,
            "rotated": rotated,
            "changelist_url": reverse("admin:clients_apiclient_changelist"),
        }
        response = TemplateResponse(request, "admin/clients/apiclient/rotated_keys.html", context)
        add_never_cache_headers(response)
        return response
