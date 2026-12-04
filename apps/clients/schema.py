"""How ApiKeyAuthentication appears in the OpenAPI schema (task 1.8).

drf-spectacular can't guess a custom authentication class, so this extension describes it:
an `Authorization` header holding `Api-Key <key>`. Loaded by ClientsConfig.ready().
"""

from drf_spectacular.extensions import OpenApiAuthenticationExtension


class ApiKeyAuthenticationScheme(OpenApiAuthenticationExtension):
    target_class = "apps.clients.authentication.ApiKeyAuthentication"
    name = "ApiKeyAuth"

    def get_security_definition(self, auto_schema):
        return {
            "type": "apiKey",
            "in": "header",
            "name": "Authorization",
            "description": "Enter the whole header value: `Api-Key nx_<prefix>_<secret>`.",
        }
