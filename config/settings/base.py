"""Settings shared by every environment.

development.py, test.py and production.py import everything from here and override
only what differs. Pick one with DJANGO_SETTINGS_MODULE, e.g. config.settings.development.
Environment variables are read only in this package (rules.md §3.1).
"""

from pathlib import Path

from celery.schedules import crontab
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
    "django_prometheus",
    # Custom applications
    "apps.core",
    "apps.clients",
    "apps.email_templates",
    "apps.notifications",
    "apps.otp",
    "apps.providers",
    "apps.analytics",
]


MIDDLEWARE = [
    # First, so every response (even errors from later middleware) carries X-Request-ID.
    "apps.core.middleware.RequestIDMiddleware",
    # HTTP metrics (django-prometheus): this pair wraps everything below it.
    "django_prometheus.middleware.PrometheusBeforeMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_prometheus.middleware.PrometheusAfterMiddleware",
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
        "analytics": config("THROTTLE_RATE_ANALYTICS", default="120/min"),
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

# Who sends the email: smtp | console | fake (Amazon SES is deferred, phases.md task 4.5).
# Tests force "fake"; production accepts only smtp or ses.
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
# Fault injection for the reliability checks (phases.md task 4.6). Rates are 0.0 to 1.0: the
# share of sends that fail with a transient or a permanent error.
FAKE_PROVIDER_TRANSIENT_RATE = config("FAKE_PROVIDER_TRANSIENT_RATE", default=0.0, cast=float)
FAKE_PROVIDER_PERMANENT_RATE = config("FAKE_PROVIDER_PERMANENT_RATE", default=0.0, cast=float)
# "" | timeout (every send times out, nothing is sent) | accept_then_timeout (a notification's
# first send is accepted and then reported as a timeout, so the retry sends it twice).
FAKE_PROVIDER_MODE = config("FAKE_PROVIDER_MODE", default="")
# Count sends per notification in Redis db 1 (key fake:sends) instead of in memory, so
# duplicates can be counted across worker processes and containers.
FAKE_PROVIDER_RECORD_IN_REDIS = config("FAKE_PROVIDER_RECORD_IN_REDIS", default=False, cast=bool)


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
# A failed publish is logged; the outbox relay publishes it again.
CELERY_TASK_PUBLISH_RETRY = False
# Task events for the celery-exporter container (queue lengths, task counts and times;
# architecture.md §14). They go to the broker, not to the result backend.
CELERY_WORKER_SEND_TASK_EVENTS = True
CELERY_TASK_SEND_SENT_EVENT = True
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

# Bound every provider call. The PROCESSING lease below is twice the hard limit.
CELERY_TASK_SOFT_TIME_LIMIT = 25
CELERY_TASK_TIME_LIMIT = 30

# Without this, Celery closes the database connection before and after every task, so each
# task reconnects to PostgreSQL. With it a pool process keeps its connection for this many
# tasks. config/celery.py still drops a broken or too old connection before each task
# (CONN_MAX_AGE, CONN_HEALTH_CHECKS). 0 turns reuse off.
CELERY_DB_REUSE_MAX = config("CELERY_DB_REUSE_MAX", default=1000, cast=int)

CELERY_TASK_QUEUES = routing.TASK_QUEUES
CELERY_TASK_ROUTES = routing.TASK_ROUTES
CELERY_TASK_DEFAULT_QUEUE = routing.BULK_QUEUE
# A route to a queue that isn't listed above is an error, not a new queue no worker reads.
CELERY_TASK_CREATE_MISSING_QUEUES = False

# Housekeeping, on the `maintenance` queue (architecture.md §9). A static schedule: exactly
# one beat process sends these. A recovery run that waited longer than a minute is dropped,
# because the next one is already queued.
CELERY_BEAT_SCHEDULE = {
    "recover-stale-processing": {
        "task": routing.RECOVER_STALE_TASK,
        "schedule": 60.0,
        "options": {"expires": 55},
    },
    "prune-outbox": {
        "task": routing.PRUNE_OUTBOX_TASK,
        "schedule": crontab(hour=3, minute=30),
    },
}


# ============================================================
# RELIABILITY (architecture.md §5.3, §9): retries, leases, outbox. Checked at startup by
# NotificationsConfig.ready().
# ============================================================

# Retries after the first attempt, for transient errors only. The wait before retry n
# (n = 0 for the first) is a random time up to base x 2^n seconds, capped ("full jitter").
EMAIL_MAX_RETRIES = config("EMAIL_MAX_RETRIES", default=5, cast=int)
OTP_MAX_RETRIES = config("OTP_MAX_RETRIES", default=3, cast=int)
EMAIL_RETRY_BASE_SECONDS = 30
OTP_RETRY_BASE_SECONDS = 1
# Longest retry countdown in seconds. An OTP email is also never retried past its expiry.
RETRY_BACKOFF_MAX_SECONDS = config("RETRY_BACKOFF_MAX_SECONDS", default=600, cast=int)
OTP_RETRY_BACKOFF_MAX_SECONDS = 10

# A PROCESSING row whose worker has shown no result for this long is taken over: its worker
# is dead, because no task outlives CELERY_TASK_TIME_LIMIT.
PROCESSING_LEASE_SECONDS = 60
# A QUEUED row that no worker has picked up for this long gets its task published again (a
# killed worker takes its prefetched tasks with it). Must exceed RETRY_BACKOFF_MAX_SECONDS,
# or a row waiting for its retry would be sent early.
STALE_QUEUED_SECONDS = config("STALE_QUEUED_SECONDS", default=900, cast=int)

# Outbox relay (manage.py run_outbox_relay): how often it looks for unpublished events when
# idle, and how many it takes at once.
OUTBOX_POLL_INTERVAL_SECONDS = config("OUTBOX_POLL_INTERVAL_SECONDS", default=1.0, cast=float)
OUTBOX_BATCH_SIZE = config("OUTBOX_BATCH_SIZE", default=100, cast=int)
# A publisher reserves an event for this long; if it dies, the event becomes available again.
OUTBOX_CLAIM_SECONDS = 30
# Longest wait between publish attempts while the broker is down.
OUTBOX_PUBLISH_BACKOFF_MAX_SECONDS = 30
# After a failed publish the API leaves new events to the relay for this long, instead of
# making every request wait for a broker that is down.
OUTBOX_FAST_PATH_PAUSE_SECONDS = 5
# Published events are deleted after this many days (prune_outbox).
OUTBOX_RETENTION_DAYS = 7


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
# After a failed connection or a timeout, a process leaves that Redis server alone for this
# long: the rate limiter allows, the OTP endpoints answer 503 at once, new emails wait for the
# outbox relay. A background check ends the pause when Redis answers again. 0 turns the pause
# off (apps/core/redis.py).
REDIS_DOWN_PAUSE_SECONDS = config("REDIS_DOWN_PAUSE_SECONDS", default=5, cast=int)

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
# LOGGING: structlog (apps/core/logging.py; architecture.md §13, §14)
# ============================================================

# NotifyX's own loggers (`apps.*`) write structured lines to stderr, in the API and in the
# workers: the event, its IDs, the request or task context, with secrets, OTP-like values and
# email addresses masked. Django's and Celery's loggers keep their defaults.
# propagate=False: inside a worker, Celery's root handler would print every line twice.
LOG_LEVEL = config("LOG_LEVEL", default="INFO")
# console (readable key=value lines) | json (one JSON object per line; production's default).
LOG_FORMAT = config("LOG_FORMAT", default="console")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "structured": {"()": "apps.core.logging.build_formatter", "log_format": LOG_FORMAT},
    },
    "handlers": {
        "console": {"class": "logging.StreamHandler", "formatter": "structured"},
    },
    "loggers": {
        "apps": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}


# ============================================================
# METRICS (apps/core/metrics.py; architecture.md §14)
# ============================================================

# The API serves /metrics itself. A worker container or the outbox relay serves its own
# metrics on this port; 0 (the default, a native process) turns that off. docker-compose.yml
# sets it, together with PROMETHEUS_MULTIPROC_DIR, which prometheus_client reads directly
# from the environment.
METRICS_PORT = config("METRICS_PORT", default=0, cast=int)
# django-prometheus would otherwise query the migrations table whenever a process starts.
PROMETHEUS_EXPORT_MIGRATIONS = False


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
