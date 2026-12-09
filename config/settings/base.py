"""Settings shared by every environment.

development.py, test.py and production.py import everything from here and override
only what differs. Pick one with DJANGO_SETTINGS_MODULE, e.g. config.settings.development.
Environment variables are read only in this package (rules.md §3.1).
"""

from pathlib import Path

from decouple import Csv, config

# Queues and routes are defined once there (rules.md §4); it imports only kombu.
from apps.notifications import routing

# ============================================================
# BASE CONFIGURATION
# ============================================================

# config/settings/base.py -> repository root
BASE_DIR = Path(__file__).resolve().parent.parent.parent

SECRET_KEY = config("SECRET_KEY")

DEBUG = config("DEBUG", default=False, cast=bool)

ALLOWED_HOSTS = config(
    "ALLOWED_HOSTS",
    default="localhost,127.0.0.1",
    cast=Csv(),
)

CSRF_TRUSTED_ORIGINS = config(
    "CSRF_TRUSTED_ORIGINS",
    default="",
    cast=Csv(),
)


# ============================================================
# APPLICATION DEFINITION
# ============================================================

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    # Third-party
    "rest_framework",
    "django_filters",
    "drf_spectacular",
    # Custom applications
    "apps.core",
    "apps.clients",
    "apps.email_templates",
    "apps.notifications",
    "apps.otp",
    "apps.providers",
]


MIDDLEWARE = [
    # First, so every response (even errors from later middleware) carries X-Request-ID.
    "apps.core.middleware.RequestIDMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]


ROOT_URLCONF = "config.urls"


TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]


WSGI_APPLICATION = "config.wsgi.application"


# ============================================================
# DJANGO REST FRAMEWORK
# ============================================================

# JSON only (architecture.md §10). Every endpoint requires an API key by default.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.clients.authentication.ApiKeyAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "EXCEPTION_HANDLER": "apps.core.exceptions.exception_handler",
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.DefaultCursorPagination",
    # Used only by viewsets that set filterset_class (rules.md §3.1: django-filter).
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "PAGE_SIZE": 50,
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    # DRF's JSONParser plus a 32-level nesting limit (deep JSON was a 500).
    "DEFAULT_PARSER_CLASSES": ["apps.core.parsers.SafeJSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    # Per-client limits on every endpoint (PRD FR-1.6): each view names its scope, and a
    # client over the limit gets 429 with Retry-After. Rates are "<count>/<s|min|hour|day>".
    "DEFAULT_THROTTLE_CLASSES": ["apps.clients.throttles.ClientRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "notifications": config("THROTTLE_RATE_NOTIFICATIONS", default="6000/min"),
        "templates": config("THROTTLE_RATE_TEMPLATES", default="300/min"),
        "otp_send": config("THROTTLE_RATE_OTP_SEND", default="600/min"),
        "otp_verify": config("THROTTLE_RATE_OTP_VERIFY", default="1200/min"),
    },
}


# ============================================================
# API DOCS: OpenAPI schema and Swagger UI (PRD FR-9.1)
# ============================================================

# A fixed Swagger UI release, never `latest`: people type their API key into this page.
SWAGGER_UI_DIST = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5.35.1"

SPECTACULAR_SETTINGS = {
    "TITLE": "NotifyX API",
    "DESCRIPTION": (
        "Email notifications for client applications. Every /api/v1/ endpoint needs the "
        "header `Authorization: Api-Key <key>`; in Swagger UI, click Authorize and enter "
        "`Api-Key <key>`."
    ),
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,  # don't list /api/schema/ itself
    "SCHEMA_PATH_PREFIX": r"/api/v1",  # tags come from the path segment after it
    "COMPONENT_SPLIT_REQUEST": True,  # separate request and response shapes
    # The docs are open to anyone, even with a wrong key (user decision 2026-12-04); the API
    # they describe is not. Production exposure is decided in Phase 6.
    "SERVE_PERMISSIONS": ["rest_framework.permissions.AllowAny"],
    "SERVE_AUTHENTICATION": [],
    "SWAGGER_UI_DIST": SWAGGER_UI_DIST,
    "SWAGGER_UI_FAVICON_HREF": f"{SWAGGER_UI_DIST}/favicon-32x32.png",
}


# ============================================================
# DATABASE CONFIGURATION
# ============================================================

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": config("POSTGRES_DB"),
        "USER": config("POSTGRES_USER"),
        "PASSWORD": config("POSTGRES_PASSWORD"),
        "HOST": config("POSTGRES_HOST", default="localhost"),
        "PORT": config("POSTGRES_PORT", default=5432, cast=int),
        # Connection management
        "CONN_MAX_AGE": config(
            "DB_CONN_MAX_AGE",
            default=600,
            cast=int,
        ),
        "CONN_HEALTH_CHECKS": config(
            "DB_CONN_HEALTH_CHECKS",
            default=True,
            cast=bool,
        ),
    }
}


# ============================================================
# EMAIL DELIVERY (architecture.md §13)
# ============================================================

# Who sends the email: smtp | console | fake (ses arrives in Phase 4). Tests force "fake";
# production accepts only smtp or ses.
EMAIL_PROVIDER = config("EMAIL_PROVIDER", default="smtp")

# Sender for clients without a from_email of their own (PRD FR-1.7).
DEFAULT_FROM_EMAIL = config("DEFAULT_FROM_EMAIL", default="no-reply@notifyx.local")

# One SMTP account for the whole system. The defaults are Mailpit: docker compose up -d mailpit,
# inbox at http://localhost:8025. Gmail: smtp.gmail.com, 587, TLS on, an App Password.
SMTP_HOST = config("SMTP_HOST", default="localhost")
SMTP_PORT = config("SMTP_PORT", default=1025, cast=int)
SMTP_USER = config("SMTP_USER", default="")
SMTP_PASSWORD = config("SMTP_PASSWORD", default="")
SMTP_USE_TLS = config("SMTP_USE_TLS", default=False, cast=bool)
# Per socket wait (connect, each reply), rules.md §7.4.
SMTP_TIMEOUT_SECONDS = config("SMTP_TIMEOUT_SECONDS", default=10, cast=int)

# EMAIL_PROVIDER=fake only: how long each send takes, like a real provider (architecture.md §13).
FAKE_PROVIDER_LATENCY_MS = config("FAKE_PROVIDER_LATENCY_MS", default=100, cast=int)


# ============================================================
# CELERY (architecture.md §9; config/celery.py reads every CELERY_* setting)
# ============================================================

CELERY_BROKER_URL = config("CELERY_BROKER_URL", default="redis://localhost:6379/0")
CELERY_BROKER_TRANSPORT_OPTIONS = {
    # Redis redelivers a message not acknowledged within this many seconds. It must stay
    # above the longest retry countdown, RETRY_BACKOFF_MAX_SECONDS (checked at startup).
    "visibility_timeout": 3600,
    "socket_timeout": 2,  # rules.md §7.4
    "socket_connect_timeout": 2,
    "priority_steps": routing.PRIORITY_STEPS,
}
# Workers wait for Redis instead of exiting when it is still starting.
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
# The API publishes once and never waits on a down broker (a POST would hang for seconds).
# A failed publish is logged; the Phase 4 outbox relay publishes it again.
CELERY_TASK_PUBLISH_RETRY = False
# Celery would turn a worker's stdout into WARNING log records. ConsoleProvider prints whole
# emails to stdout, and email bodies must never go through logging (rules.md §8).
CELERY_WORKER_REDIRECT_STDOUTS = False

# Never pickle (rules.md §3.2).
CELERY_TASK_SERIALIZER = "json"
CELERY_ACCEPT_CONTENT = ["json"]

# Notification status lives in PostgreSQL, so there is no result backend (D5).
CELERY_TASK_IGNORE_RESULT = True
CELERY_RESULT_BACKEND = None

# Acknowledge after the task finishes: a crashed worker means redelivery, not loss.
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True

# Bound every provider call. The hard limit also sets the PROCESSING lease (Phase 4).
CELERY_TASK_SOFT_TIME_LIMIT = 25
CELERY_TASK_TIME_LIMIT = 30

CELERY_TASK_QUEUES = routing.TASK_QUEUES
CELERY_TASK_ROUTES = routing.TASK_ROUTES
CELERY_TASK_DEFAULT_QUEUE = routing.BULK_QUEUE
# A route to a queue that isn't listed above is an error, not a new queue no worker reads.
CELERY_TASK_CREATE_MISSING_QUEUES = False

# Longest retry countdown in seconds (architecture.md §5.3); retries arrive in Phase 4.
RETRY_BACKOFF_MAX_SECONDS = config("RETRY_BACKOFF_MAX_SECONDS", default=600, cast=int)


# ============================================================
# REDIS (architecture.md §8): db 0 broker, db 1 cache and rate limits, db 2 OTP store
# ============================================================

REDIS_CACHE_URL = config("REDIS_CACHE_URL", default="redis://localhost:6379/1")
REDIS_OTP_URL = config("REDIS_OTP_URL", default="redis://localhost:6379/2")
# Every Redis call is bounded (rules.md §7.4).
REDIS_SOCKET_TIMEOUT_SECONDS = 2
# Retries after a failed connection, e.g. a pooled connection Redis closed on restart. Kept
# low (redis-py's own default is 10) so a request fails fast with 503 while Redis is down.
# Timeouts are never retried: the command may already have run (apps/core/redis.py).
REDIS_RETRY_ATTEMPTS = config("REDIS_RETRY_ATTEMPTS", default=1, cast=int)

CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_CACHE_URL,
        "OPTIONS": {
            "socket_connect_timeout": REDIS_SOCKET_TIMEOUT_SECONDS,
            "socket_timeout": REDIS_SOCKET_TIMEOUT_SECONDS,
        },
    }
}


# ============================================================
# OTP (architecture.md §5.2, §8, §11; PRD FR-4). Checked at startup by OtpConfig.ready().
# ============================================================

# Two separate secrets, required in every environment: OTP_HASH_SECRET keys the HMAC that
# verifies codes, OTP_ENCRYPTION_KEY is the Fernet key of the workers' delivery copy. The API
# and the workers must share both. development.py derives them from SECRET_KEY when unset.
OTP_HASH_SECRET = config("OTP_HASH_SECRET", default="")
OTP_ENCRYPTION_KEY = config("OTP_ENCRYPTION_KEY", default="")

# How long a code stays valid (FR-4.4: default 300 s, allowed 60 to 900 s).
OTP_TTL_MIN_SECONDS = 60
OTP_TTL_MAX_SECONDS = 900
OTP_TTL_SECONDS = config("OTP_TTL_SECONDS", default=300, cast=int)
# Wrong codes allowed per challenge; the last one deletes it (FR-4.6).
OTP_MAX_ATTEMPTS = config("OTP_MAX_ATTEMPTS", default=5, cast=int)
# Per client and recipient (FR-4.8). A cooldown of 0 turns it off.
OTP_RESEND_COOLDOWN_SECONDS = config("OTP_RESEND_COOLDOWN_SECONDS", default=60, cast=int)
OTP_MAX_SENDS_PER_HOUR = config("OTP_MAX_SENDS_PER_HOUR", default=5, cast=int)
# Allowed `purpose` values (FR-4.11).
OTP_PURPOSES = config("OTP_PURPOSES", default="login,password_reset,email_verification", cast=Csv())
# The OTP email: a client's own template with this name wins over the system template that
# migration email_templates 0002 seeds (FR-3.6).
OTP_TEMPLATE_NAME = "otp_default"


# ============================================================
# LOGGING (interim until structlog in Phase 5; architecture.md §13, §14)
# ============================================================

# NotifyX's own loggers (`apps.*`) print the message plus their IDs as key=value, to stderr,
# in the API and in the workers. Django's and Celery's loggers keep their defaults.
# propagate=False: inside a worker, Celery's root handler would print every line twice.
LOG_LEVEL = config("LOG_LEVEL", default="INFO")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "key_value": {
            "()": "apps.core.logging.KeyValueFormatter",
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
        },
    },
    "filters": {
        # Safety net: masks OTP-like and secret fields before a line is printed (phases.md 3.6).
        "redact_secrets": {"()": "apps.core.logging.RedactSecretsFilter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "key_value",
            "filters": ["redact_secrets"],
        },
    },
    "loggers": {
        "apps": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}


# ============================================================
# PASSWORD VALIDATION
# ============================================================

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


# ============================================================
# INTERNATIONALIZATION
# ============================================================

LANGUAGE_CODE = "en-us"

TIME_ZONE = "Asia/Kolkata"

USE_I18N = True

USE_TZ = True


# ============================================================
# STATIC FILES
# ============================================================

STATIC_URL = "static/"

STATIC_ROOT = BASE_DIR / "staticfiles"


# ============================================================
# DEFAULT PRIMARY KEY
# ============================================================

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
