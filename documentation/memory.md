# NotifyX — Project Memory

| | |
|---|---|
| **Purpose** | Living record of NotifyX's current state, decisions and work history |
| **Last updated** | 2026-12-16 |
| **Last repository scan** | 2026-12-11 (start of the "how to generate the Authorization API key" question: no manual file changes, only `.ruff_cache/` files were newer; answered from `create_api_client` and the admin rotate action, no code changed; follow-up the same day: the user's `create_api_client demo-shop` gave "already exists", so the dev DB already has a client `demo-shop`; scan again found no manual changes; second follow-up: why the `create_api_client` command exists and where such a command is used, explanation only, scan clean; third follow-up: lost key (no recovery, rotate in the admin) and where the command's code lives, explanation only, scan clean; fourth follow-up: line-by-line explanation of the `APIClient` model, explanation only, scan clean; fifth follow-up: what is left in Phases 5 and 6 besides production work, answered from phases.md, scan clean; sixth follow-up: steps to open the Grafana dashboard; `docker ps` showed Docker Desktop was not running at that moment, nothing started by the assistant, scan clean; seventh follow-up: Grafana login refused after the user set `GRAFANA_ADMIN_PASSWORD` in `.env`; cause explained: the `notifyx-grafana-1` container and its `grafana_data` volume date from 2026-12-10, and Grafana takes the admin password from the environment only when its database is first created; nothing changed by the assistant, scan clean; eighth follow-up: the user said the API runs on port 8001; checked: `docker/prometheus/prometheus.yml` already targets `host.docker.internal:8001`, all 5 Prometheus targets `up`, `/metrics` on 8001 answers 200; the assistant's earlier chat step that said port 8000 was wrong; scan clean; ninth follow-up: the user logged in to Grafana with the default password and set a new one; next steps given (open "NotifyX Overview" in the folder NotifyX, send traffic, look at the 12 panels); the dashboard itself is still not confirmed by the user; scan clean; later the same day Phase 5 was marked done (work log); last scan of the day: the "explain Redis in this project" question, explanation only, no manual changes; then the "explain Celery in this project" question, explanation only, scan clean; then the "explain the outbox" question, explanation only, scan clean; then the "explain dead letters" question, explanation only, scan clean; then the chat was written to a markdown file in the user's Downloads folder (outside the repo, from a session export), scan clean); 2026-12-14: the "what is remaining in Phase 6.3" question, answered from phases.md, next steps item 3d, `load_tests/` and the missing `documentation/benchmarks.md`; no file newer than memory.md, nothing else changed; same day, the gunicorn image request: scan clean before the work, Docker Desktop was not running and was started by the assistant; then the scenario C trial on gunicorn: scan clean, only `load_tests/.api_key` (git-ignored) is new afterwards; then the "where do the 130 ms go" investigation: scan clean, no repo file changed except this one; then the move of the benchmarks to the compose PostgreSQL: scan clean before the work; then the re-measurement on a quiet machine: scan clean, no repo file changed except this one; then the benchmark defaults and the 60% CPU launcher: scan clean before the work; then the formal runs and benchmarks.md: the scan before them found only the assistant's own files of this session; later scans the same day: only the assistant's own files; 2026-12-15, the scenario D runs: scan clean, Docker Desktop was not running and was started by the assistant; then the "explain the Redis outage wait" question: scan clean; then "why the pause in all three places" and "can the pause get stuck forever", explanations only, scans clean; then the pause fix: the scan found CRLF line endings in every file and four files with the time 12:18 that the assistant had not edited (work log); 2026-12-16: the "what real-world problem does NotifyX solve" question, answered from prd.md §1 and §2, explanation only, scan clean; follow-up the same day: the same answer in a Problem, How it works, Challenge, What you did, Result format, results quoted from benchmarks.md §1, explanation only, scan clean; later the same day, the background check for Redis: scan clean, Docker Desktop not running and started by the assistant; then "how much of 6.3 is left", answered from phases.md and benchmarks.md §7, scan clean; then the pre-commit YAML fix: scan clean) |
| **Update rule** | After every request: [rules.md §2.6](rules.md#26-project-memory-documentationmemorymd) |
| **Related docs** | [prd.md](prd.md) · [architecture.md](architecture.md) · [rules.md](rules.md) · [phases.md](phases.md) · [NotifyX_Project_Overview.md](NotifyX_Project_Overview.md) |

> This file is written **last** in every request. Its modification time is the baseline for the next manual-change scan.

---

## 1. Current status

| Item | State |
|---|---|
| Stage | Implementation; **Phase 1 complete (2026-12-04)**; **Phase 2 complete (2026-12-08)**; **Phase 3 complete (2026-12-09)**; **Phase 4 complete (2026-12-10; task 4.5, Amazon SES, deferred by the user)**; **Phase 5 complete (2026-12-11; 5.1 and the SES parts of 5.2 deferred with SES by the user)** |
| Active phase | None. Phase 5 ✅ done 2026-12-11 (scope without SES, user decision 2026-12-10): 5.3 analytics, 5.4 structured logging and 5.5 metrics built; acceptance 4 and 5 passed (the user looked at the Grafana dashboard on 2026-12-11 and said "dashboard theek hai, Phase 5 done mark kar do"). Deferred with SES: 5.1, the SES parts of 5.2, acceptance 1 to 3. Phase 6 starts when the user says so. Evidence in [phases.md](phases.md#phase-5--monitoring-and-tracking) |
| Phase progress | Phases 1, 2, 3, 4 and 5 ✅ Done (4.5, 5.1 and the SES parts of 5.2 deferred with SES); Phase 6 ⬜ Not started ([phases.md](phases.md#progress)) |
| Code | `config/` + `apps/` layout. `apps/core` provides the shared base. `apps/clients` has the `APIClient` model, API-key authentication (the DRF default, with `IsAuthenticated`), the `create_api_client` command and the admin. `apps/email_templates` has versioned `EmailTemplate` rows, sandboxed rendering and `/api/v1/templates/`. `apps/notifications` has the `Notification` model, the state machine (`enums.py`, `services.transition()`), `create_notification()`, `publish()`, `deliver()`, the Celery tasks and `/api/v1/notifications/` (POST stores and queues, answers 202 with the status at that moment, normally `QUEUED`, and never calls the provider; GET list with filters; GET detail). `apps/providers` has the provider protocol and errors, `FakeProvider` (with `FAKE_PROVIDER_LATENCY_MS`), `ConsoleProvider`, `SMTPProvider` (Django mail) and `registry.get_provider()`. API docs: `/api/schema/` (OpenAPI 3) and `/api/docs/` (Swagger UI), open without a key. **Phase 2:** `config/celery.py` (Celery app `notifyx`, every `CELERY_*` setting, exposed as `config.celery_app`); `apps/notifications/routing.py` (queues `otp`/`bulk`/`maintenance`, routes by task name, broker priorities, `check_matches_enums()`); `apps/notifications/retry.py` (retry cap check); both checks run in `NotificationsConfig.ready()`; `apps/notifications/tasks.py` (`send_email`, `send_otp_email`, both call `deliver()`); `docker/redis/redis.conf`. **Workers run in Docker:** `worker-otp` (queue `otp`, concurrency 4, prefetch 1) and `worker-bulk` (`bulk,maintenance`, concurrency 8, prefetch multiplier 4), image `notifyx-app:dev` from `Dockerfile`, stop grace 40 s. `load_tests/isolation_check.py` for the 2.5 check. **Logging (interim):** `apps.*` loggers print the event plus its fields as key=value (`apps/core/logging.py`, `LOGGING` in base.py, `LOG_LEVEL`), in the API and the workers; structlog replaces it in Phase 5 **Phase 3:** `apps/otp` (startapp; `conf.py` startup check, `store.py` Redis keyspace and two Lua scripts, `services.py` send/deliver/verify, serializers, views, urls) behind `POST /api/v1/otp/send/` (202) and `POST /api/v1/otp/verify/` (200); `apps/core/crypto.py` (HMAC, Fernet, recipient hash), `apps/core/redis.py` (one client per Redis db, 2 s timeouts, 1 retry on connection errors), `apps/clients/throttles.py` (per-client fixed-window rate limits on every endpoint, Redis db 1); `Notification.otp_challenge_id` and `expires_at`; `deliver()` hooks (`extra_context`, `after_send`, `DeliveryCancelled`); system template `otp_default`; `RedactSecretsFilter` on the console log handler **Phase 4:** `apps/notifications/outbox.py` (`enqueue_event`, `dispatch` fast path, `relay_batch`, `prune`); models `OutboxEvent`, `NotificationAttempt`, `DeadLetter` and `Notification.idempotency_key`/`request_fingerprint` (migration 0003); `services.accept_notification()` (Idempotency-Key), `deliver()` now returns a `Delivery` and records attempts, retries transient errors, dead-letters exhausted retries and bugs, and takes over a `PROCESSING` row past the 60 s lease; `recover_stale()`, `replay_dead_letter()`; `retry.py` (`calculate_retry_delay`, `check_settings`); tasks `recover_stale_processing` and `prune_outbox` on `maintenance` via `CELERY_BEAT_SCHEDULE`; commands `run_outbox_relay` and `replay_dead_letters`; admins for the three new models (dead-letter replay action); (`apps/providers/ses.py` and boto3 were added and removed again on 2026-12-10; `EMAIL_PROVIDER=ses` raises `ImproperlyConfigured`); `FakeProvider` fault injection and Redis send counter; `IdempotencyConflict` (409); compose services `outbox-relay` and `beat`; `load_tests/reliability_check.py`. `services.publish()` is gone (the outbox replaced it) **Phase 5:** `apps/core/logging.py` rewritten for structlog (`build_formatter` console or JSON, `redact` processor, `bind_request`/`bind_client`/`bind_task`); `apps/core/metrics.py` (the `notifyx_*` metrics, recording functions, `start_metrics_server`); `/metrics` on the API (django-prometheus middleware and URL); Celery signals in `config/celery.py` (task log context, metrics server in the worker's main process); `apps/analytics` (startapp, no tables) behind `GET /api/v1/analytics/`; `NotificationDetailSerializer` with `attempts`; `outbox.measure()` and the relay's gauges; compose profile `monitoring` (celery-exporter, Prometheus, Grafana) with `docker/prometheus/` and `docker/grafana/`; `notifyx_queue_length` gauge (`outbox.measure_queues()`), `metrics.initialize()` (series start at 0), `host.docker.internal` in development `ALLOWED_HOSTS` |
| Tests | **Test files are temporary** (rules.md golden rule 8, 2026-12-08): run, deleted and reported within the request that made them. The Phase 1 suite in `tests/` stays (item 33, user decision): 612 tests, all passing on 2026-12-10 (608 after Phase 5, plus 4 added to the kept `tests/unit/test_smtp_provider.py` with the SMTP login fix) (2 kept tests updated for Phase 5: the detail's `attempts` field, the analytics operation in the API docs; 4 for Phase 4). Phase 5 had 28 temporary tests, Phase 4 had 69: all passed, then deleted. Run the suite with `python -m pytest` (`pytest.exe` is blocked by Smart App Control); it needs Redis |
| CI | Not set up (Phase 6) |
| Waiting on the user | The go-ahead for Phase 6. Confirmation of items 69 to 71 and 73 (Phase 5 implementation choices). **The user commits Phases 3, 4 and 5 themselves** (the assistant runs no git). Item 63 (SES in the planning docs). Item 41 (local ports). Item 39 (per-task DB reconnect; before the Phase 6 benchmarks). Item 29 (not blocking) |

## 2. Repository snapshot

Kept up to date with each request; last checked against the real tree on 2026-12-10 after Phase 4 (excluding `.git/`, `.venv/`, `__pycache__/`, `.ruff_cache/`, `.pytest_cache/`, `.coverage`).

```text
notifyX/                              # repository root (contains .git)
├── .env.example                      # DJANGO_ENV removed; DJANGO_SETTINGS_MODULE explained; Phase 3: REDIS_CACHE_URL, REDIS_OTP_URL, REDIS_RETRY_ATTEMPTS, THROTTLE_RATE_*, OTP_* (keys empty: derived in development)
├── .gitignore                        # + .ruff_cache/, .pytest_cache/, .coverage, htmlcov/
├── .pre-commit-config.yaml           # pre-commit-hooks v6.0.0 + ruff-pre-commit v0.17.6
├── .venv/                            # Python 3.14.5 virtualenv (gitignored)
├── docker-compose.yml                # postgres:17, redis:7.4 (runs docker/redis/redis.conf since 2.1), axllent/mailpit:v1.33.1; 2.4: x-worker anchor + worker-otp, worker-bulk (env_file .env, overrides POSTGRES_HOST=host.docker.internal, CELERY_BROKER_URL=redis://redis:6379/0, SMTP to mailpit with empty SMTP_USER/SMTP_PASSWORD, stop_grace_period 40s); 2.5: EMAIL_PROVIDER from WORKER_EMAIL_PROVIDER (default smtp), FAKE_PROVIDER_LATENCY_MS; Phase 3: workers get REDIS_CACHE_URL and REDIS_OTP_URL on the redis service; 2026-12-10: worker SMTP values from WORKER_SMTP_* (default Mailpit); Phase 4: services outbox-relay (manage.py run_outbox_relay) and beat (schedule file in /tmp) on the same anchor; FAKE_PROVIDER_TRANSIENT_RATE/PERMANENT_RATE/MODE, FAKE_PROVIDER_RECORD_IN_REDIS=True, RETRY_BACKOFF_MAX_SECONDS and STALE_QUEUED_SECONDS passed to the containers
├── docker-compose.bench.yml          # 2026-12-14: override for benchmarks; api, workers, relay, beat and migrate use the compose postgres (POSTGRES_HOST postgres, port 5432), which is published on 127.0.0.1:5433 (BENCH_POSTGRES_PORT); used through COMPOSE_FILE
├── docker/prometheus/prometheus.yml  # Phase 5: scrape jobs api (host.docker.internal:8001; the API runs with `python manage.py runserver 8001`; this line said 8000 until it was corrected on 2026-12-11), worker-otp, worker-bulk, outbox-relay (9100), celery-exporter (9808)
├── docker/grafana/provisioning/      # Phase 5: datasources/prometheus.yml, dashboards/dashboards.yml, dashboards/notifyx-overview.json (12 panels)
├── docker/redis/redis.conf           # task 2.1: maxmemory-policy noeviction, appendonly yes, appendfsync everysec, dir /data
├── Dockerfile                        # task 6.1 (2026-12-14): two stages on python:3.14-slim (3.14.11), packages in /opt/venv, non-root user notifyx, default command gunicorn (config/gunicorn.py); image notifyx-app:dev, used by the api and the workers
├── .dockerignore                     # task 2.4: .env, .git, .venv, caches, documentation/, tests/, load_tests/ stay out of the image
├── manage.py                         # default config.settings.development
├── pytest.ini                        # config.settings.test, strict markers, layer markers
├── pyproject.toml                    # ruff (line 100, S rules, docs excluded; tests ignore S101/S105/S106) + coverage
├── documentation/
│   ├── NotifyX_Project_Overview.md   # source overview (read-only)
│   ├── prd.md
│   ├── architecture.md
│   ├── rules.md
│   ├── phases.md
│   ├── benchmarks.md                 # 2026-12-14: recorded runs of scenarios 0, A, B, C under the 60% CPU cap, A and B also with a backlog (500 ms), scenario D (2026-12-15)
│   └── memory.md                     # this file
├── requirements/
│   ├── base.txt                      # runtime, exact pins, no channels; + Jinja2 3.1.6, MarkupSafe 3.0.4 (task 1.5); + django-filter 26.2 (task 1.6); + drf-spectacular 0.30.0 and its deps, PyYAML moved here (task 1.8); packaging 26.3 moved here (task 2.4, kombu's redis extra); + cryptography 51.0.1, cffi 2.1.1, pycparser 3.12 (Phase 3, user-approved). boto3 and its four packages were added and removed again on 2026-12-10; + structlog 26.1.0, prometheus_client 0.26.0, django-prometheus 2.5.0 (Phase 5, user-approved)
│   ├── development.txt               # -r base + ruff, pre-commit, pytest, pytest-django, pytest-cov, pytest-mock, factory-boy (+ pinned deps)
│   └── production.txt                # -r base + gunicorn 27.0.1 (2026-12-14)
├── config/
│   ├── __init__.py                   # exposes celery_app (task 2.1)
│   ├── gunicorn.py                   # task 6.1 (2026-12-14): bind 0.0.0.0:8000, gthread, 4 workers x 4 threads, timeout 30 s, worker_tmp_dir /dev/shm, no access log, child_exit marks the process dead for prometheus_client
│   ├── celery.py                     # task 2.1: Celery("notifyx"), CELERY_* settings, autodiscover; defaults to production settings
│   ├── urls.py                       # admin/, api/v1/notifications/, api/v1/ → email_templates router (templates/), api/schema/, api/docs/; handler404/handler500; api/v1/otp/ (Phase 3)
│   ├── wsgi.py · asgi.py             # default config.settings.production
│   └── settings/
│       ├── __init__.py
│       ├── base.py                   # shared; reads env via decouple; rest_framework, django_filters + apps.*; REST_FRAMEWORK (JSON only, handler, pagination, DjangoFilterBackend); RequestIDMiddleware first; CELERY_* block + RETRY_BACKOFF_MAX_SECONDS (task 2.1), imports apps.notifications.routing; FAKE_PROVIDER_LATENCY_MS (2.5); CELERY_WORKER_REDIRECT_STDOUTS False (recheck); LOG_LEVEL + LOGGING: KeyValueFormatter on the `apps` logger, propagate False (item 40); Phase 3: apps.otp installed, DEFAULT_THROTTLE_CLASSES/RATES, REDIS_* + CACHES (db 1), OTP_* block, RedactSecretsFilter on the console handler
│       ├── development.py            # DEBUG default True; derives OTP_HASH_SECRET and OTP_ENCRYPTION_KEY from SECRET_KEY when .env has none (architecture D17)
│       ├── test.py                   # MD5 hasher, Redis db 10–12, never-eager Celery, fake provider (latency 0), dummy AWS env, OTP TTL 5 s; LOGGING: `apps` logger without handlers, propagates to root for caplog; Phase 3: REDIS_CACHE_URL db 11 (CACHES built from base), fixed test-only OTP keys
│       └── production.py             # existing DEBUG/ALLOWED_HOSTS checks + security block
├── apps/
│   ├── __init__.py
│   ├── email_templates/              # task 1.5; label email_templates (D11)
│   │   ├── models.py                 # EmailTemplate (+ EmailTemplateQuerySet.latest_active); unique (api_client, name, version) nulls_distinct=False; body + version>=1 checks
│   │   ├── rendering.py              # ImmutableSandboxedEnvironment x2 (HTML autoescape / text), StrictUndefined; validate_template, render_email, RenderedEmail
│   │   ├── services.py               # create_template, create_version (row lock, then max+1), resolve; resolve() falls back to system templates, the client's own wins (FR-3.6)
│   │   ├── serializers.py · views.py (EmailTemplateViewSet) · urls.py (SimpleRouter) · admin.py (view-only)
│   │   └── migrations/0001_create_emailtemplate.py · 0002_seed_otp_default_template.py (data: system otp_default v1)
│   ├── clients/                      # task 1.4; label clients
│   │   ├── models.py                 # APIClient (name unique, key_prefix idx, key_hash, from_email "", is_active, last_used_at)
│   │   ├── services.py               # generate_api_key, hash_api_key, create_client, get_client_for_key, rotate_key, deactivate, touch_last_used
│   │   ├── authentication.py         # ApiKeyAuthentication ("Authorization: Api-Key nx_<8hex>_<43>")
│   │   ├── schema.py                 # drf-spectacular extension: the ApiKeyAuth security scheme (loaded in apps.py ready())
│   │   ├── throttles.py              # Phase 3: ClientRateThrottle (per client and throttle_scope, atomic fixed window in Redis db 1, allows requests if Redis is down), parse_rate, check_rates (ClientsConfig.ready())
│   │   ├── admin.py                  # no add/delete; deactivate + rotate actions (keys shown once, no-store)
│   │   ├── templates/admin/clients/apiclient/rotated_keys.html
│   │   ├── management/commands/create_api_client.py
│   │   └── migrations/0001_create_apiclient.py
│   ├── core/                         # task 1.3; label core; no tables
│   │   ├── apps.py · models.py (UUIDModel, TimeStampedModel)
│   │   ├── exceptions.py             # NotifyXError, NotFound, TemplateError, ServiceUnavailable, InvalidTransition, exception_handler; Phase 3: RateLimited (Retry-After), OTPError, OTPInvalid, OTPExpired, OTPAttemptsExceeded; NotifyXError.response_headers()
│   │   ├── middleware.py             # RequestIDMiddleware (X-Request-ID)
│   │   ├── pagination.py             # DefaultCursorPagination (-created_at, 50, max 200)
│   │   ├── viewsets.py               # ClientScopedViewSet (client_field="api_client")
│   │   ├── validators.py             # validate_recipient(), MAX_EMAIL_LENGTH = 254
│   │   ├── serializers.py            # api_time_zone(), APIDateTimeField, APIModelSerializer (API timestamps in IST, +05:30)
│   │   ├── parsers.py                # SafeJSONParser: DRF JSONParser + 32-level nesting limit (deep JSON was a 500)
│   │   ├── views.py                  # not_found / server_error (JSON envelope)
│   │   ├── crypto.py                 # Phase 3: hmac_sha256_hex, constant_time_equals, recipient_hash (32 hex), encrypt/decrypt (Fernet, OTP_ENCRYPTION_KEY), DecryptionError
│   │   ├── redis.py                  # Phase 3: otp_redis() db 2, cache_redis() db 1, client_for(url) cached; 2 s timeouts, REDIS_RETRY_ATTEMPTS on connection errors only; 2026-12-15: may_use, mark_down, mark_up, guard, RedisPaused (pause of REDIS_DOWN_PAUSE_SECONDS per process and server after a failure); 2026-12-16: a background thread pings the paused server once per pause, no request tries it
│   │   ├── metrics.py                # Phase 5: notifyx_* counters, histograms and outbox gauges; recording functions; exposition_registry (multiprocess aware), start_metrics_server, process_exited
│   │   └── logging.py                # Phase 5: structlog (build_formatter, redact, configure_structlog, bind_request/bind_client/bind_task). Before Phase 5: KeyValueFormatter (message + extras as key=value, line breaks escaped); interim until structlog (Phase 5); Phase 3: RedactSecretsFilter
│   ├── otp/                          # Phase 3 (startapp); name apps.otp, label otp; no tables
│   │   ├── apps.py                   # ready() runs conf.check_settings()
│   │   ├── conf.py                   # startup check: keys (length, Fernet, differ), TTL range, attempts, cooldown, hourly cap, purposes
│   │   ├── store.py                  # Redis db 2 keyspace (architecture §8); Lua: issue (limits + invalidate + create), record_attempt; consume, discard, delivery_token, discard_delivery_copy
│   │   ├── services.py               # generate_otp, hash_otp, verify_otp_hash, is_expired; send_otp, deliver_otp, verify_otp
│   │   ├── serializers.py · views.py (OtpSendView, OtpVerifyView; throttle scopes otp_send, otp_verify) · urls.py
│   │   ├── models.py · admin.py      # one-line placeholders (state lives in Redis)
│   │   └── migrations/__init__.py
│   ├── providers/                    # task 1.7 (startapp); name apps.providers, label providers; no models yet
│   │   ├── base.py                   # EmailMessage (repr hides PII), SendResult, EmailProvider protocol, ProviderError → Transient/Permanent (.code)
│   │   ├── fake.py                   # FakeProvider: records per notification, messages_for/sends_for/reset; waits FAKE_PROVIDER_LATENCY_MS per send (2.5); Phase 4: transient/permanent rates, modes timeout and accept_then_timeout, send counter in Redis db 1 (fake:sends)
│   │   ├── console.py                # ConsoleProvider: writes the MIME email to stdout (not logging)
│   │   ├── smtp.py                   # SMTPProvider (EmailMultiAlternatives + get_connection), build_email, new_message_id, classify_smtp_error
│   │   ├── registry.py               # get_provider(): one instance per name; unknown or ses → ImproperlyConfigured
│   │   ├── models.py · admin.py · views.py   # one-line placeholders (ProviderEvent and the webhook come in Phase 5)
│   │   └── migrations/__init__.py
│   ├── analytics/                    # Phase 5 (startapp); name apps.analytics, label analytics; no tables
│   │   ├── services.py               # summary(api_client, start, end): 5 aggregate SELECTs (counts, latency avg and p95 via percentile_cont, retries, dead letters)
│   │   ├── serializers.py · views.py (AnalyticsView, throttle scope analytics) · urls.py
│   │   └── models.py · admin.py      # one-line placeholders; migrations/__init__.py
│   └── notifications/                # task 1.6; name apps.notifications, label notifications
│       ├── apps.py                   # ready() runs retry.check_retry_cap() (task 2.1) and routing.check_matches_enums() (Phase 2 recheck)
│       ├── enums.py                  # Status (8), Kind, Priority; TRANSITIONS table; can_transition()
│       ├── routing.py                # task 2.2: queue/task names, TASK_QUEUES (own direct exchange each), TASK_ROUTES, TASK_FOR_KIND, PRIORITY_STEPS [0,3,6], BROKER_PRIORITY; check_matches_enums(); imports only kombu and django.core.exceptions at the top
│       ├── retry.py                  # Phase 4: max_retries, retry_ceiling, calculate_retry_delay (full jitter), check_settings() (run in ready())
│       ├── outbox.py                 # Phase 4: enqueue_event, dispatch (fast path, never raises, 5 s pause after a broker error), relay_batch, prune; 30 s reservation instead of holding a row lock while publishing
│       ├── management/commands/      # Phase 4: run_outbox_relay.py (--once; SIGTERM finishes the batch), replay_dead_letters.py (--id, --reason, --since, --dry-run)
│       ├── models.py                 # Notification (Phase 1 columns; 5 indexes; status/kind/priority checks; PROTECT FKs); Phase 3: otp_challenge_id, expires_at (nullable) + check notification_otp_fields_only_for_otp
│       ├── services.py               # create_notification() (+ on_commit publish), publish(), transition(), deliver(); send_now() removed in 2.3; Phase 3: create_otp_notification(), cancel(reason), DeliveryCancelled, deliver(extra_context=, after_send=)
│       ├── tasks.py                  # task 2.3: send_email (bulk) → services.deliver(); send_otp_email (otp) → apps.otp.services.deliver_otp() (Phase 3)
│       ├── serializers.py            # create input (32 KB / no-NUL context), 202 shape, detail/list shape (no context)
│       ├── filters.py                # status, kind, recipient, created_after (>=), created_before (<); naive time = IST (changed 2026-11-26)
│       ├── views.py (NotificationViewSet; POST stores and queues, answers QUEUED) · urls.py (SimpleRouter, empty prefix) · admin.py (view-only) · throttle_scope notifications
│       └── migrations/0001_create_notification.py · 0002_add_otp_fields.py · 0003_add_reliability_models.py (OutboxEvent, NotificationAttempt, DeadLetter, idempotency columns, notif_status_queued_idx)
├── tests/
│   ├── __init__.py
│   ├── conftest.py                   # layer markers, e2e skip, autouse Redis guard, api_client, client fixtures, order_receipt_template, fake_provider, notification_payload
│   ├── helpers.py                    # layer_of, assert_test_redis_db, flush_test_redis, make_email_message
│   ├── factories.py                  # ClientAppFactory, EmailTemplateFactory, NotificationFactory
│   ├── testapp/                      # test-only app (Record model, /whoami/ view + urls; no migrations), installed only by test settings
│   ├── unit/                         # helpers, test env, validators, exceptions, middleware, core models, pagination, viewsets, client services/command/admin, email renderer, template services/admin, state machine, notification services/admin, parsers, core serializers; 1.7: provider base/fake/console/smtp/registry, deliver, production settings (subprocess)
│   ├── api/                          # test_authentication.py, test_template_api.py, test_notification_api.py, test_json_limits.py, test_api_docs.py (Redis guard active)
│   ├── security/                     # test_template_sandbox.py, test_api_permissions.py (cross-tenant 404s: templates and notifications), test_delivery_privacy.py
│   ├── integration/                  # test_template_versions.py (concurrent PUTs), test_notification_transitions.py (8 concurrent claims, one wins); transaction=True
│   └── reliability/ · e2e/           # __init__.py only
├── load_tests/README.md              # Locust arrives in Phase 6; how to run the isolation check
├── load_tests/bench_stack.py         # 2026-12-14: plan / up / locust / down; gives a benchmark run 60% of the logical cores as Docker CPU limits (api 42%, worker-bulk 25%, postgres 15%, worker-otp 8%, Locust 8% of the budget), one gunicorn process per whole API CPU; runs Locust in a container (image notifyx-locust:bench)
├── load_tests/reliability_check.py   # Phase 4: run / report / idempotency; counts statuses, attempts, dead letters and duplicate fake sends; refuses unless DEBUG and unless a worker answered with the fake provider
├── load_tests/isolation_check.py     # task 2.5: 1,000 bulk + 10 OTP-kind emails on the dev stack, prints OTP queue wait and the bulk backlog; DEBUG only; Phase 3: the OTPs are real (send_otp), not rows written directly
└── .env                              # created by the user from .env.example (gitignored; never read)
```

The old `notifyX/` project folder no longer exists (the user deleted it, with the old `.env`, on 2026-11-20).

**Progress toward the target layout** ([architecture.md §12.2](architecture.md#122-current-state--target)):

| Step | State |
|---|---|
| 1. Move the project to the repo root; `.venv/` at root | ✅ (`.env` still to be moved by the user) |
| 2. Rename `notifyX/notifyX/` → `config/` | ✅ |
| 3. Split settings into `base` / `development` / `test` / `production` | ✅ `DJANGO_ENV` replaced by `DJANGO_SETTINGS_MODULE` |
| 4. Move the app to `apps/notifications/`; `/api/v1/notifications/` route | ✅ Stub view and `app_name = "myapp"` removed; namespace `notifications` (its routes arrived with task 1.6) |
| 5. Split requirements; pin versions; remove `channels` | ✅ |
| 6. `pytest.ini`, `tests/` layer folders, `load_tests/` | ✅ Task 1.2 |

**Stack:** Python 3.14.5 · Django 6.0.1 · DRF 3.18.3 · Celery 5.7.0 · redis-py 8.1.0 · psycopg[binary] 3.3.9 · python-decouple 3.8 (all exact pins) · dev: ruff 0.17.6, pre-commit 4.7.0, pytest 9.2.0, pytest-django 4.14.0, pytest-cov 7.1.0, pytest-mock 3.17.0, factory-boy 3.3.3 (Faker 40.54.0, coverage 7.17.3). `TIME_ZONE = "Asia/Kolkata"`, `USE_TZ = True`; PostgreSQL configured from environment variables.

**Local environment (checked 2026-11-20):**
- A native PostgreSQL 18 Windows service (`postgresql-x64-18`) listens on port 5432. Compose `postgres` also publishes on 5432 (`POSTGRES_PORT`), so only one of them can run at a time.
- Docker 29.8.0 and Compose v5.5.1 are installed. **2026-11-25:** the assistant started Docker Desktop (user choice (a)) and ran `docker compose up -d redis`. `notifyx-redis-1` (`redis:7.4`, volume `notifyx_redis_data`) is healthy on port 6379 and answers `PONG`. The postgres and mailpit containers have not been started. Docker Desktop does not start by itself: on 2026-11-26 it was launched again, and Redis came back up on its own (`restart: unless-stopped`). MarkupSafe's C speedups load fine under Smart App Control.
- **Smart App Control is on (enforce mode).** It blocks:
  - the `psycopg-binary` DLL ("An Application Control policy has blocked this file"), so `import psycopg` fails in `.venv`;
  - every `.exe` launcher that pip generates for console scripts, such as `pre-commit.exe`, `django-admin.exe` and pre-commit-hooks' `check-toml.exe` (exit 126).

  It allows the signed `python.exe` (so use `python -m <tool>`) and `ruff.exe`. psycopg falls back to its pure-Python implementation when PG 18's `libpq.dll` is on `PATH`, whether prepended or appended; tested.
- **psycopg fix in use: `.venv\Lib\site-packages\notifyx_libpq.pth`.** It is local to this machine, because `.venv` is gitignored. At every interpreter start in `.venv`, it:
  - appends `C:\Program Files\PostgreSQL\18\bin` to the process `PATH` if it is missing;
  - sets `PSYCOPG_IMPL=python`, so the blocked DLL is never attempted.

  It works in any terminal (cmd or PowerShell, activated or not) without a VS Code restart. **If `.venv` is recreated, recreate this file.** PG 18 `bin` is also in the user `Path`. That only helps processes started after the change, which is not true of VS Code instances started earlier.
- **System Python** (`C:\Program Files\Python314`) also has global packages: Django 6.0.1, DRF 3.17.1, celery 5.6.3 and python-decouple 3.8, but no psycopg. Always activate `.venv`:
  - PowerShell: `.venv\Scripts\Activate.ps1`;
  - Command Prompt: `.venv\Scripts\activate.bat`.
- **2026-12-04:** Docker Desktop running; `notifyx-redis-1` healthy; `notifyx-mailpit-1` started by the assistant (`docker compose up -d mailpit`, inbox http://localhost:8025). The compose postgres container `notifyx-postgres-1` (volume `notifyx_postgres_data`) was created and migrated for acceptance criterion 1 with `POSTGRES_PORT=5433`, then stopped; the native PG 18 stays the development database on 5432. A plain `docker compose up -d` would now recreate postgres on 5432 and clash with the native service. The user's dev DB is migrated, with clients `demo` and `demo1`.

## 3. Key decisions

Architecture decisions D1–D15 are in [architecture.md §15](architecture.md#15-decision-log). Decisions made in conversation:

| Date | Decision | Recorded in |
|---|---|---|
| 2026-11-19 | Planning docs created: PRD, architecture, rules, phases | `documentation/` |
| 2026-11-19 | Planning docs live in `documentation/` (moved there by the user) | architecture.md §12.1 |
| 2026-11-19 | AI assistants never run git commands, unless the user asks for that specific request and approves it | rules.md §2.5 |
| 2026-11-19 | Testing: pytest + pytest-django; DRF `APIClient`; pytest-mock; pytest-cov; factory-boy; `celery[pytest]`; Locust; Ruff; GitHub Actions. Layers: unit, API, integration, security, reliability, e2e, performance, regression. Coverage ≥ 80% overall, ≥ 90% OTP. TDD. | testing-strategy.md, rules.md §10 |
| 2026-11-20 | `memory.md` is updated after every request, including manual changes found by scanning the repository | rules.md §2.6 |
| 2026-11-20 | Restructure approved and done as task 1.1 (`config/` + `apps/`, 4 settings modules, `DJANGO_SETTINGS_MODULE`) | phases.md 1.1, this file §2 |
| 2026-11-20 | Compose PostgreSQL publishes on host port 5432 (user's choice), via `${POSTGRES_PORT:-5432}`. The native PG 18 service must be stopped while it runs | docker-compose.yml |
| 2026-11-20 | Approved: remove `channels`; pin `psycopg[binary]==3.3.9` and `python-decouple==3.8`; add `ruff==0.17.6` and `pre-commit==4.7.0` to development | requirements/ |
| 2026-11-20 | `.venv/` at the root; the old `notifyX/venv/`, the stub app files and the old project folder were deleted (user approved). The user moves `.env` by hand | — |
| 2026-11-20 | The user runs `pre-commit install` themselves (it writes git hooks) and pastes the log | .pre-commit-config.yaml |
| 2026-11-20 | `production.py` reads `ALLOWED_HOSTS` with no default, so the "must be configured" check can actually fail. Development and test keep the `localhost,127.0.0.1` default | config/settings/production.py |
| 2026-11-20 | Default settings: `manage.py` uses development; `wsgi.py`/`asgi.py` use production | manage.py, config/wsgi.py |
| 2026-11-20 | Ruff excludes `documentation/`, because ruff 0.17 also formats Python blocks inside Markdown | pyproject.toml |
| 2026-11-20 | Test packages approved (the user said "start 1.2" after the list was presented): pytest 9.2.0, pytest-django 4.14.0, pytest-cov 7.1.0, pytest-mock 3.17.0, factory-boy 3.3.3, with their dependencies pinned | requirements/development.txt |
| 2026-11-20 | Fixtures that need later models are added with their tasks: `client_app`/`other_client_app`/`auth_client` (1.4), `notification_payload` (1.6), `fake_provider` (1.7). The OTP hash secret and Fernet key come in Phase 3 (`cryptography`); the Celery pytest plugin in Phase 2 | phases.md 1.2, tests/conftest.py |
| 2026-11-20 | The Redis flush guard is one autouse fixture in `tests/conftest.py`, applied by layer (api/integration/security/reliability), instead of one conftest per folder. The safety logic lives in `tests/helpers.py` and is unit-tested | tests/ |
| 2026-11-20 | Smoke check uses 22 real smoke tests instead of an empty suite, because pytest exits 5 when no tests are collected | phases.md 1.2 |
| 2026-11-20 | Ruff ignores S105/S106 in `tests/`, where dummy secrets are expected | pyproject.toml |
| 2026-11-20 | **Rule:** updating `memory.md` is pre-approved; never ask permission, in any mode, including manual mode. The user declined ("not now") adding a Claude Code settings allow rule for it | rules.md rule 12, §2.2, §2.6 |
| 2026-11-20 | `created_at` uses the database clock (`db_default=Now()`) (resolves §4 item 14). On PostgreSQL, Django returns the value right after `create()` (tested) | apps/core/models.py |
| 2026-11-20 | Only Phase 1 errors exist now: `NotFound`, `TemplateError`, `ServiceUnavailable` and `InvalidTransition`. `RateLimited`, the OTP errors and `IdempotencyConflict` come in their phases | apps/core/exceptions.py |
| 2026-11-20 | Error handling: every 5xx is logged at ERROR with `exc_info` and answered with `internal_error`/"Something went wrong." with empty details, except a deliberate `ServiceUnavailable` (503), which keeps its public message. DRF codes are mapped to the architecture codes (invalid → `validation_error`, not_authenticated → `authentication_failed`, permission_denied → `forbidden`, throttled → `rate_limited`), keeping the `WWW-Authenticate`/`Retry-After`/`Allow` headers. Django `handler404`/`handler500` return the same envelope | apps/core/exceptions.py, views.py |
| 2026-11-20 | `X-Request-ID` is accepted only if it matches `[A-Za-z0-9_-]{1,64}`; otherwise a new UUID4 is generated | apps/core/middleware.py |
| 2026-11-20 | `validate_recipient()` returns the normalized address. It rejects CR/LF first, then length > 254, then spaces, then Django's format check. It strips whitespace, lowercases only the domain and never logs the address. This is based on the user's own proposal, with the review fixes they approved | apps/core/validators.py |
| 2026-11-20 | DRF is JSON only (renderer and parser), with `PAGE_SIZE` 50. Default DRF authentication stays until `ApiKeyAuthentication` arrives in 1.4 | config/settings/base.py |
| 2026-11-20 | A test-only app (`tests/testapp`, `Record` model, no migrations) is installed only in test settings, to test the abstract models, pagination and `ClientScopedViewSet` against real PostgreSQL. `makemigrations --check` stays clean under both settings | tests/testapp, config/settings/test.py |
| 2026-11-25 | Redis for API tests: option (a), Redis in Docker via compose (resolves §4 item 10) | docker-compose.yml |
| 2026-11-25 | API key format `nx_<prefix>_<secret>`: `prefix = secrets.token_hex(4)` (8 hex characters, stored in `key_prefix`, indexed, not unique; lookup compares every candidate), `secret = secrets.token_urlsafe(32)` (43 characters). `key_hash` is the SHA-256 hex of the whole key, compared with `hmac.compare_digest`. Malformed keys are rejected by regex before any query | apps/clients/services.py |
| 2026-11-25 | `ApiKeyAuthentication` returns `(client, client)`: `request.user` and `request.auth` are both the `APIClient`, which has `is_authenticated = True`. It is the DRF default, with `IsAuthenticated`. No header or another scheme makes the request anonymous (401 via the permission). A malformed, unknown or inactive key gets 401 with the single message "Invalid API key."; the key is never echoed | apps/clients/authentication.py, base.py |
| 2026-11-25 | `from_email` is stored as `""` when unset, not NULL (Django convention; ruff DJ001). It is normalized and validated with `validate_recipient()` | apps/clients/models.py, services.py |
| 2026-11-25 | `last_used_at` is set by a conditional UPDATE using the database clock, at most once per client per minute | services.touch_last_used |
| 2026-11-25 | Admin: no add (use the command) and no delete (deactivate instead); the key hash is hidden. The rotate action shows the new keys on one page with `Cache-Control: no-store`, never via the messages framework (cookie/session) | apps/clients/admin.py |
| 2026-11-25 | Authentication is tested through the real stack with the test-only `/whoami/` view (`@pytest.mark.urls("tests.testapp.urls")`) until the real endpoints exist | tests/api/test_authentication.py |
| 2026-11-26 | Approved: Jinja2 3.1.6 (with MarkupSafe 3.0.4) in `base.txt`; app label `email_templates` (D11); the two architecture.md §7 wording fixes (`key_prefix`, `from_email`) | requirements/base.txt, architecture.md |
| 2026-11-26 | Rendering uses `ImmutableSandboxedEnvironment` (a stricter `SandboxedEnvironment` that also blocks mutating methods) with `StrictUndefined`. Two environments: HTML autoescaped; subject and text not. No loader, so `include`/`extends` can't read files | apps/email_templates/rendering.py |
| 2026-11-26 | Error shapes. Syntax errors: `400 template_error`, message "Syntax error in <field> on line N: ...", details `{"field", "line"}`. Undefined variable: "Template variable 'x' is undefined.", details `{"context": ["Missing variable: x"]}` (as in architecture §10). Sandbox violations and runtime errors also become `template_error` | rendering.py |
| 2026-11-26 | The rendered subject must be a single line (CR/LF from context → `template_error`), against header injection. The source subject is also one line, at most 998 characters (RFC 5322) | rendering.py, serializers.py |
| 2026-11-26 | Bodies are at most 256 KB of UTF-8 each; at least one body is required (serializer, service and a DB check constraint); `version >= 1` is a DB check | serializers.py, models.py |
| 2026-11-26 | Versioning: POST creates v1; a duplicate name gives 400 `validation_error` on `name`. PUT is a full new version (n+1, `201`). PATCH and DELETE are 405. GET list and detail show the latest active version (`latest_active()`, a NOT EXISTS subquery), cursor-paginated newest first. `create_version` locks the existing rows and only then reads `MAX(version)`, so concurrent PUTs get distinct numbers (tested; the test fails 2 of 3 runs without the lock) | services.py, views.py |
| 2026-11-26 | `EmailTemplate.api_client` is a nullable FK with `on_delete=PROTECT` (NULL = system template, Phase 3). Rows are immutable by convention (services only insert); the admin is view-only | models.py, admin.py |
| 2026-11-26 | The core exception handler maps Django `ValidationError` (raised by services) to `400 validation_error`, using `message_dict`, or `non_field_errors` for a plain message | apps/core/exceptions.py |
| 2026-11-26 | Known gap: the Jinja2 sandbox doesn't cap CPU time (e.g. nested loops); Celery task time limits come in Phase 2. Rendered output size is not capped | rendering.py docstring |
| 2026-11-26 | **New apps are created with `startapp`** (the user chose option b), then fixed to project conventions. The steps: `mkdir apps\<name>` and `python manage.py startapp <name> apps\<name>`. Then in `apps.py` set `name="apps.<name>"` and `label`. Delete `tests.py` (tests live in `tests/`). Remove the placeholder imports and comments in `models.py`/`admin.py`/`views.py` (ruff F401), and run `ruff format` | next apps: providers (1.7), otp (Phase 3), analytics (Phase 5) |
| 2026-11-26 | User answers for task 1.6, all option (a): later-phase `Notification` columns come in their phases (item 11); the Phase 1 synchronous send walks `PENDING → QUEUED → PROCESSING → SENT` with the state machine unchanged (item 12, implemented in 1.7); both FKs `on_delete=PROTECT` (item 13); GET never echoes `context`, and the list filters are `status`, `kind`, `recipient`, `created_after`, `created_before` (item 15). django-filter 26.2 approved and installed (item 8) | apps/notifications |
| 2026-11-26 | `transition(notification_id, to, *, allowed_from, **fields) -> bool`. It checks every `allowed_from → to` pair against `enums.TRANSITIONS` before touching the database (`InvalidTransition` otherwise, also for an empty `allowed_from`). Then it runs one conditional UPDATE that writes the status, the lifecycle timestamp (`queued_at`/`processing_started_at`/`sent_at`/`failed_at`) and `updated_at`, all with `Now()`, plus `fields`. `fields` may not set `status` or the timestamp the call writes (`TypeError`). It returns False for zero rows (no-op) | services.py |
| 2026-11-26 | POST: an unknown (or another client's) template gives `400 template_error`, details `{"template": ["Unknown template: x"]}` (testing-strategy §8), not 404. `kind` is not an input; this endpoint always creates `STANDARD`. The response is `202 {id, status, kind, created_at}` | services.py, serializers.py |
| 2026-11-26 | `context`: a JSON object, at most 32 KB of compact UTF-8 JSON (bytes, not characters), with no U+0000 in any key or string. PostgreSQL JSONB can't store U+0000; without the check the INSERT fails with 500 (verified by a mutation run). `priority` and the `status`/`kind` filters accept any case; values are stored and returned in UPPERCASE | serializers.py, filters.py |
| 2026-11-26 | Detail/list shape: `id, status, kind, priority, recipient, template` (name)`, template_version, attempt_count, last_error_code, provider_message_id, created_at, queued_at, processing_started_at, sent_at, failed_at`. No `context` and no `updated_at`. `last_error_code` is stored as `""` (as `from_email`) and returned as `null`; `provider_message_id` is a nullable unique column | serializers.py, models.py |
| 2026-11-26 | Notification timestamps are output in UTC with `Z` (architecture §10) through the new `apps/core/serializers.UTCModelSerializer`. DRF otherwise uses `TIME_ZONE` (+05:30). The templates API still outputs +05:30 (open item 20) **(superseded the same day by the IST decision below)** | apps/core/serializers.py |
| 2026-11-26 | **API timestamps are IST** (user's answer to item 20: "IST ma"). Every API timestamp is ISO-8601 in `Asia/Kolkata` with the offset (`2026-11-26T15:30:00+05:30`); a filter time without an offset is read as IST. Pinned in `apps/core/serializers.py` (`APIDateTimeField`, `APIModelSerializer`, `api_time_zone()` from `TIME_ZONE`), so `timezone.activate()` elsewhere can't change it. Used by the notification and template serializers. architecture.md §10 and decision D16 updated | apps/core/serializers.py, filters.py |
| 2026-11-26 | **JSON bodies nest at most 32 levels** (item 22, user said yes). `apps/core/parsers.SafeJSONParser` is the DRF default parser: it turns a parser `RecursionError` and any body deeper than 32 levels into `400 validation_error` "JSON is nested deeper than 32 levels.". Probe before the fix: depths up to 10,000 were stored (202); 16,000 parsed but `json.dumps` raised `RecursionError` (500); about 20,000 broke the parser (500) | apps/core/parsers.py, base.py |
| 2026-11-26 | architecture.md §7 wording approved (item 21) and edited: the five indexes as built, the `api_client` FK without its own index, the check constraints, `last_error_code` stored `""` and returned `null`, and the columns arriving in Phases 3/4/5. Also §10 (IST, depth limit, example), §12.1 tree (`parsers.py`, `serializers.py`) and D16 | architecture.md |
| 2026-11-26 | Filters: `recipient` is normalized like on create (domain lowercased); `created_after` is inclusive, `created_before` exclusive; a time without an offset is read as UTC. An invalid value gives `400 validation_error` naming the parameter. `DjangoFilterBackend` is the global `DEFAULT_FILTER_BACKENDS`, and is active only where a viewset sets `filterset_class` | filters.py, base.py |
| 2026-11-26 | Indexes: `(api_client, -created_at)`, `(api_client, status, -created_at)`, `(api_client, kind, -created_at)`, `(api_client, recipient, -created_at)` (one per list filter, rules §5) and `(status, processing_started_at)`. The `api_client` FK has `db_index=False`, because every composite index starts with it. DB check constraints on `status`, `kind` and `priority`. The admin is view-only. `notification_created` is logged at INFO with IDs and the template name/version, never the recipient or context (stdlib logging until structlog) | models.py, admin.py, services.py |
| 2026-12-04 | **Task 1.7 decisions approved** (user: "6 questions na haa answer che", items 23–28): POST stays `202` with the real status after the send; a transient error ends `FAILED` in Phase 1 (retries in Phase 4); `ConsoleProvider` writes to stdout and `production.py` refuses `console`/`fake`; new setting `SMTP_TIMEOUT_SECONDS` (10) in `.env.example` and architecture.md §13; `SMTPProvider` uses Django's `EmailMultiAlternatives` + `get_connection()`; one system SMTP account in `.env` (`SMTP_*` names), per-client SMTP only as a later feature | §4 items 23–28, task 1.7 |
| 2026-12-04 | **Task 1.7 implementation details.** `deliver()` claims `QUEUED → PROCESSING` with `attempt_count + 1` (False → `delivery_skipped`, no-op), renders the pinned version, sends outside any transaction, then `SENT` (`provider_message_id`, `last_error_code` cleared) or `FAILED`. Failure codes: the provider's code, `template_error`, or `unhandled_error` (logged with traceback; also a misconfigured `EMAIL_PROVIDER`). If the row moved during the send, the result isn't written (`delivery_result_not_recorded` WARNING). Logs: `email_sent` (INFO, `duration_ms`), `email_send_failed` (ERROR); IDs, provider and code only. SMTP codes: 4xx and network errors are Transient (`smtp_connection_error`, `smtp_timeout`, `smtp_temporary_error`, `smtp_recipient_deferred`, `smtp_sender_deferred`); 5xx and setup errors are Permanent (`smtp_rejected`, `smtp_recipient_refused`, `smtp_sender_refused`, `smtp_auth_failed`, `smtp_not_supported`, `smtp_error`). Server reply text never enters the error. `SMTPProvider` opens and closes the connection itself: a failed QUIT after acceptance is a WARNING (`smtp_close_failed`), not a failed send. Our own `Message-ID` (sender's domain) is the `provider_message_id`. Production refuses any `EMAIL_PROVIDER` other than `smtp`/`ses`. Test settings pin SMTP to `localhost:1025` with no credentials and `DEFAULT_FROM_EMAIL=no-reply@notifyx.test` | apps/providers, apps/notifications/services.py, config/settings |
| 2026-12-04 | **Task 1.8 approvals.** Package: "haa package ni manjuri che": drf-spectacular 0.30.0 with attrs 26.1.0, inflection 0.5.1, jsonschema 4.26.0, jsonschema-specifications 2025.9.1, referencing 0.37.0, rpds-py 2026.9.1 and uritemplate 4.2.0; PyYAML 6.0.3 (already installed via pre-commit) also gets a runtime pin. Its metadata lists Django 6.0 and Python 3.14; Windows cp314 wheels exist; installed in `.venv`, and Smart App Control did not block `rpds-py` (imports checked). Docs access: `/api/schema/` and `/api/docs/` open without an API key (user's choice); production exposure to be decided in Phase 6. Commit: the user commits 1.7 themselves (no git by the assistant) | requirements/, config/ (task 1.8) |
| 2026-12-08 | **Phases no longer pre-scope test files** (user: "remove the tests file scope from each phases and next tasks"). Removed from phases.md: every phase's **Tests** section, the "Testing focus" column and lines, and the test-only tasks (2.5 Celery test setup, 4.1 gap test, Stubber tests, SNS test fixtures, 6.2 test gaps/coverage/e2e, the CI E2E job). Removed testing-strategy.md §18 (per-phase test files). Kept unchanged: the TDD and testing rules (rules.md golden rule 8, §2.1, §10), testing-strategy.md otherwise, CI test/coverage steps, Locust load tests, Phase 1's done tasks and evidence | phases.md, testing-strategy.md |
| 2026-12-08 | **Response style rule** (user's pasted table). Every response: get to the point, simple words, Hinglish in chat, English in every repo file, short pieces, bullets or tables, spacing between lines, no em-dashes. New work-log headings use a colon instead of an em-dash | rules.md golden rule 13, §2.7 |
| 2026-12-08 | **Test files are temporary; no testing rules in the docs** (user: "saari md files mei se test ki files and uske rules delete kardo and kahi bhi rules nahi likhne hai", plus a new rule). New rules.md golden rule 8: an AI assistant may create test files during a request, then runs them, deletes them before the request ends, and shows their output in the chat. `testing-strategy.md` deleted; testing rules and test-file references removed from rules.md, prd.md (FR-9.4 and NFR-Q1 to Q5 removed, FR-9.5 CI without tests), architecture.md (D15 withdrawn) and phases.md. Kept: Locust load tests and benchmarks (item 34), the read-only overview, memory.md history, and Phase 1 done-task lines that describe files still in the repo | rules.md, prd.md, architecture.md, phases.md |
| 2026-12-08 | **Phase 2 keeps Celery** (item 30 answered "option A"): no in-process threads, no PostgreSQL queue. prd.md, architecture.md and rules.md stay as they are | this file §4 item 30 |
| 2026-12-08 | **Interim key=value logging** (item 40, user chose (b)). `apps/core/logging.py` `KeyValueFormatter` appends every `extra` field as `key=value` after the message (call order kept; `\r`/`\n` escaped so a value can't forge a line; traceback after the line; the record is not changed). base.py `LOGGING`: handler on the `apps` logger only, level `LOG_LEVEL` (default INFO, in `.env.example`; already listed in architecture §13), `propagate: False` (Celery's root handler would print each line twice in workers), `disable_existing_loggers: False`. test.py keeps the old behaviour: `apps` without handlers, propagating to root for caplog. structlog (Phase 5) replaces it | apps/core/logging.py, config/settings, .env.example, architecture §12.1/§13/§14, phases.md |
| 2026-12-08 | **Phase 2 recheck fixes** (user: "recheck Phase 2 with the docs"; an independent reviewer agent found no missing Phase 2 requirement). Code: `CELERY_WORKER_REDIRECT_STDOUTS = False` (Celery otherwise turns a worker's stdout, including `ConsoleProvider` emails, into WARNING log records; rules §8); `routing.check_matches_enums()` run in `ready()` (a Kind or Priority without a mapping would otherwise fail inside `publish()` after the commit); compose workers get empty `SMTP_USER`/`SMTP_PASSWORD` (Mailpit takes no login) and `stop_grace_period: 40s` (Docker's 10 s default would kill a send inside the 30 s task limit). Docs: Phase 2 known gaps listed in full (Redis down at `on_commit`, DB error at the claim, worker death or hard limit mid-send) with the `?status=` workaround; architecture §5.1 phase note, §9 events (Phase 5) and beat (Phase 4) marked, `worker_redirect_stdouts` row, §12.1 `services.py` and `isolation_check.py`; stale text fixed in `config/celery.py` (rules §11, settings default), `.env.example`, `registry.py` (task 4.5), `services.py`, `views.py`, `rendering.py`, rules §3.2/§11, `pyproject.toml`, `pytest.ini`, `development.txt`; Phase 4 tasks 4.2 (claim) and 4.6 (latency) marked as already done; "What this phase demonstrates" no longer claims the Phase 6 comparison | config/, apps/, docker-compose.yml, docs |
| 2026-12-08 | **Fake provider latency and the isolation check** (item 37, user: "go ahead"). `FakeProvider.send()` sleeps `FAKE_PROVIDER_LATENCY_MS` (read per send, outside the lock; default 100, 0 in tests). The workers' provider is switchable in compose (`WORKER_EMAIL_PROVIDER`, default `smtp`; `FAKE_PROVIDER_LATENCY_MS`). The 2.5 script lives in `load_tests/` (kept out of the image by `.dockerignore`), uses a dedicated dev client `isolation-check`, writes OTP-kind rows directly (the OTP endpoint is Phase 3) and refuses to run without DEBUG. **Phase 2 marked done**; Flower stays deferred (not a checkbox) | apps/providers/fake.py, config/settings/base.py, docker-compose.yml, load_tests/ |
| 2026-12-08 | **Queue dashboard deferred** (item 38): the user wants one, but only after every phase is done ("baad mei sochenge"). No Flower or other dashboard until then | this file §4 item 38 |
| 2026-12-08 | **Task 2.4 decisions** (item 36 answered "a"). A development `Dockerfile` now (python:3.14-slim, `requirements/production.txt`, non-root, no gunicorn), to become the Phase 6 multi-stage image; `.dockerignore` keeps `.env` and tests out. The workers use the host's PostgreSQL through `host.docker.internal` (the development database, shared with the native API), Redis and Mailpit by service name; `env_file: .env` with Docker overrides. Concurrency from `WORKER_OTP_CONCURRENCY`/`WORKER_BULK_CONCURRENCY` (4/8, compose-only, in `.env.example` and architecture §13). `restart: unless-stopped`. Flower (optional) not added: item 38 | Dockerfile, .dockerignore, docker-compose.yml |
| 2026-12-08 | **`packaging==26.3` moved from development.txt to base.txt.** kombu's `redis` extra requires it (exact pin) and its Redis transport imports it; the production install lacked it, so the first worker containers crashed with `ModuleNotFoundError: packaging`. Locally it came with pre-commit. Same package and version, no new dependency (like PyYAML in 1.8) | requirements/ |
| 2026-12-11 | **Phase 5 is done** (user: "dashboard theek hai, Phase 5 done mark kar do"), with 5.1 and the SES parts of 5.2 deferred with SES. The user logged in to Grafana and looked at "NotifyX Overview" themselves | phases.md progress table, acceptance 4 |
| 2026-12-10 | **SMTP login with one AUTH mechanism** (bug fix, item 74, user: "Haan, fix karo"). `SMTPProvider` opens Django's SMTP backend without credentials and authenticates itself with the first of `PLAIN`, `LOGIN` that the server offers (`smtp.login()` in `apps/providers/smtp.py`), never with `smtplib.login()`. A refused login is now `smtp_auth_failed` (permanent, one attempt); a server offering neither mechanism is `smtp_not_supported`. CRAM-MD5 is no longer tried. New `SMTPProvider.check_login()`: connect and log in, send nothing | apps/providers/smtp.py, tests/unit/test_smtp_provider.py |
| 2026-12-10 | **Phase 5 go-ahead** (user: "Haan, start karo"; items 64 to 68 approved). Built 5.3, 5.4, 5.5 and the detail's `attempts`. Analytics range parameters are `created_after` and `created_before` (not `from`/`to` as first proposed: the same names as the notification list's filters, and `from` is a Python keyword). Throttle rate `THROTTLE_RATE_ANALYTICS` 120/min. New settings `LOG_FORMAT`, `METRICS_PORT`, `GRAFANA_ADMIN_PASSWORD`; `PROMETHEUS_MULTIPROC_DIR` is set only in the containers. The three monitoring images are in a compose profile and were not pulled or started, because the user asked during the work why they are needed | phases.md Phase 5, architecture.md §10, §12.1, §13, §14, rules.md §8 |
| 2026-12-10 | **Phase 5 scope without SES** (user: "Haan, baaki 3"): build 5.3 analytics, 5.4 structured logging and 5.5 metrics and dashboards; 5.1 provider webhooks and the SES parts of 5.2 are deferred with SES. Not started: its ask-first items 64 to 68 wait for the user | this file §4 |
| 2026-12-10 | **Phase 4 is done** (user: "Phase 4 done maan lo"), with task 4.5 (Amazon SES) deferred | phases.md progress table |
| 2026-12-10 | **SES removed, Gmail SMTP is the provider** (user: "SES ka code hata do"). The user had meant "no SES" when choosing Gmail; the assistant had read "Abhi Gmail, SES baad mei" plus the approval of items 50 and 56 as "write the code now, use it later". Removed: `apps/providers/ses.py`, the registry entry, the `AWS_REGION`/`SES_*` settings, the `.env.example` block, and the pins boto3, botocore, jmespath, s3transfer, urllib3 (also uninstalled from `.venv`). `EMAIL_PROVIDER=ses` raises `ImproperlyConfigured` again. Task 4.5 is unticked and marked deferred. prd.md and architecture.md still describe SES as the planned production provider (not edited: ask-first) | apps/providers/, config/settings/, requirements/base.txt, phases.md 4.5 |
| 2026-12-10 | **Phase 4 implementation choices confirmed** (items 58 to 61, user: "Haan, confirm"): outbox reservation instead of a held lock (D20), republishing lost tasks after `STALE_QUEUED_SECONDS` (D21), attempt outcome `CANCELLED` and the empty outcome (D22), dead-lettering a send whose worker keeps dying (D23) | architecture.md §15 |
| 2026-12-10 | **Phase 4 go-ahead** (user: "Ab phase 4 ke baaki proposals approve karke start karo"; items 49 to 56 approved as proposed). boto3 1.44.22 (+ botocore, jmespath, s3transfer, urllib3) added; three new tables and the idempotency columns; `Idempotency-Key` only on `POST /notifications/` (same body 200, other body 409, at most 255 visible ASCII characters, fingerprint = SHA-256 of the validated body); retry policy as architecture §5.3 (`n` starts at 0); OTP delivery gets retries, attempt rows and an outbox event, nothing else changes; the fake provider counts sends in Redis db 1; order 4.1, 4.2, 4.3, 4.4, 4.6, 4.5; `SESProvider` built without touching AWS | phases.md Phase 4, architecture.md §5.1, §5.3, §7, §8, §9, §13 |
| 2026-12-10 | **Phase 4 implementation details.** Retries are counted per run from the database (`attempt_count`, or the attempts since the last replay), not from Celery's counter, so tasks use `max_retries=None`. Celery's `retry()` raises `Reject` when the broker refuses the retry message: the task then writes an outbox event with the same delay. Attempt rows are inserted in the claim's transaction with an empty outcome and closed with the result; an abandoned one gets `error_code` `lease_expired`. Transient: `TransientProviderError`, `ServiceUnavailable`, redis connection and timeout errors, `OperationalError`, `SoftTimeLimitExceeded`, `TimeoutError`. Permanent: other `ProviderError`s and `TemplateError`. Anything else: `unhandled_error` plus a dead letter, with only the exception class name stored. A database outage inside the task is retried by the task wrapper itself. botocore uses `total_max_attempts: 1` (the docs said `max_attempts: 1`, which would allow one retry; rules §7.4 and D13 wording fixed) | apps/notifications/, apps/providers/ses.py, rules.md §7.4 |
| 2026-12-10 | **Gmail now, SES later** (user: "Abhi Gmail, SES baad mei", item 57). The worker containers' SMTP account is overridable: `SMTP_HOST`/`PORT`/`USE_TLS`/`USER`/`PASSWORD` come from `WORKER_SMTP_*` with Mailpit defaults (`mailpit`, `1025`, `False`, empty login). They never fall back to `SMTP_USER`/`SMTP_PASSWORD`, so a real login in `.env` is never sent to Mailpit. The user puts the Gmail address and App Password into `.env` themselves, then recreates the workers. SES (task 4.5) stays in Phase 4, last | docker-compose.yml, .env.example, architecture.md §13 |
| 2026-12-09 | **Phase 3 choices confirmed** (items 45 to 47): 45 "haan": development derives the OTP keys from `SECRET_KEY` when `.env` has none, production requires them (D17). 46 "haan": per-client rate limits are a redis-py fixed-window DRF throttle that allows requests if Redis db 1 is down (D18). 47 "abhi nahi, taaki purana output same rahe": system templates stay out of `GET /api/v1/templates/` (D19). Phase 3 closed | architecture.md §8, §12.1, §13, §15; rules.md §3.1; phases.md |
| 2026-12-09 | **Phase 3 go-ahead** (user: "Go", all four ask-first items yes): `cryptography` 51.0.1 added (+ cffi 2.1.1, pycparser 3.12); OTP design D6 confirmed (HMAC hash + Fernet delivery copy, IDs-only tasks; open item 4); `apps/otp` created with `manage.py startapp`; own Redis client retry setting (`REDIS_RETRY_ATTEMPTS`, default 1, connection errors only). Also asked: no other API may break, check the code before and after, professional optimized code | phases.md Phase 3, this file §6 |
| 2026-12-08 | **Task 2.3 decisions** (user: "Go with your proposals", items 32 and 35). `publish()` writes `PENDING → QUEUED` first, then sends the task, so a fast worker never finds the row `PENDING`; on a broker error it logs WARNING `notification_publish_failed` (IDs and the error class only) and leaves the row `QUEUED` without a task (Phase 2 known gap, closed by the Phase 4 outbox). `CELERY_TASK_PUBLISH_RETRY = False`: measured 4.2 s to fail against a dead port on Windows (`localhost` tries ::1 and 127.0.0.1 at 2 s each). The task carries the ID only; queue from `routing.TASK_FOR_KIND[kind]`; priority only for STANDARD. `create_notification()` registers publish with `transaction.on_commit` (plain values only). Kept Phase 1 tests updated to the async flow; the `send_now` tests removed. architecture.md §5.1, §6, §9 and §10 example updated | apps/notifications/, config/settings/base.py, architecture.md |
| 2026-12-08 | **Findings during 2.3.** Celery autodiscovery is lazy: `tasks.py` is imported when a worker starts, not by the API (it publishes by name). An embedded test worker sets the root log level to ERROR in the test process, so a temporary worker check must restore logging. redis-py 8 defaults to 10 retries: a plain `ping()` to a dead port took 48.6 s, so the Phase 3 Redis client (`apps/core/redis.py`) needs its own retry setting | this file |
| 2026-12-08 | **Task 2.1/2.2 details.** Celery app name `notifyx`; `config/celery.py` defaults to `config.settings.production`, like `wsgi.py` (a server process); development sets it explicitly. Settings: JSON only, `task_ignore_result`, `result_backend` None, `acks_late`, `reject_on_worker_lost`, soft/hard limits 25/30 s, `broker_connection_retry_on_startup`; transport options `visibility_timeout` 3600, `socket_timeout`/`socket_connect_timeout` 2 s (rules §7.4), `priority_steps` [0, 3, 6]. Task events (`worker_send_task_events`) wait for Phase 5 and `beat_schedule` for Phase 4. Queues: each has its own direct exchange with routing key = name; default queue `bulk`; `task_create_missing_queues` off. Priorities: HIGH 0, NORMAL 3, LOW 6 (Redis serves 0 first; verified with real Redis). `routing.py` imports only kombu, because `base.py` imports it while settings load. `RETRY_BACKOFF_MAX_SECONDS` (600) added now for the startup check, which runs in `NotificationsConfig.ready()`. No new dependency | config/, apps/notifications/, docker/redis/redis.conf, .env.example |
| 2026-12-04 | **Task 1.8 details.** `drf_spectacular` in `INSTALLED_APPS`, `DEFAULT_SCHEMA_CLASS` AutoSchema. `SPECTACULAR_SETTINGS`: title "NotifyX API", version 1.0.0, `SCHEMA_PATH_PREFIX` `/api/v1`, `COMPONENT_SPLIT_REQUEST`, `SERVE_INCLUDE_SCHEMA` off, `SERVE_PERMISSIONS` AllowAny and `SERVE_AUTHENTICATION` [] (docs open even with a wrong key). Swagger UI pinned to `swagger-ui-dist@5.35.1` (released 2026-11-19; `latest` 5.36.0 was 11 days old), favicon from the same version. `apps/clients/schema.py` describes `ApiKeyAuthentication` as `ApiKeyAuth` (apiKey in the `Authorization` header). `@extend_schema` on the custom `create`/`update` views gives the real request serializers and the 202/201 answers. PyYAML's pin moved from development.txt to base.txt (runtime dependency now) | config/settings/base.py, config/urls.py, apps/clients/schema.py, views |

## 4. Open questions and pending confirmations

**Proposed in the planning docs, not yet explicitly confirmed by the user:**

1. ~~Restructure the scaffold to the target layout (architecture.md §12.2) as Phase 1 task 1.1.~~ Approved and done 2026-11-20.
2. ~~`requirements.txt` changes: remove `channels`, pin `psycopg` and `python-decouple`, split into `base` / `development` / `production`.~~ Approved and done 2026-11-20.
3. ~~App label `email_templates` instead of the overview's `templates` (D11).~~ Confirmed by the user 2026-11-26.
4. ~~OTP protection design: HMAC hash for verification plus a Fernet-encrypted delivery copy in Redis; broker messages carry IDs only (D6).~~ Confirmed by the user 2026-12-09 and built in Phase 3.
5. Additions beyond the overview: `DeadLetter` model (D8), `Idempotency-Key` header (FR-2.3), SES `notification_id` tag (D12).
6. Whether to add testing notes to `NotifyX_Project_Overview.md`. It was left untouched because rules.md treats it as read-only.
7. Whether to add a `CLAUDE.md` that points AI assistants to `rules.md`, `memory.md` and `phases.md`.

**Raised 2026-11-20 in the Phase 1 notification plan, awaiting the user:**

8. Dependencies for Phase 1 (ask-first, rules §2.3). Versions from the dry run:
   - **Runtime:** Jinja2 3.1.6 approved and installed 2026-11-26 (with MarkupSafe 3.0.4). django-filter 26.2 approved and installed 2026-11-26 (task 1.6). drf-spectacular 0.30.0 (1.8) approved 2026-12-04 and installed in `.venv` (pins go into `requirements/base.txt` with task 1.8).
   - **Dev:** all approved and installed 2026-11-20 (ruff and pre-commit for 1.1; pytest, pytest-django, pytest-cov, pytest-mock and factory-boy for 1.2).
   - **Pins and removals:** approved and done 2026-11-20.
9. ~~Local PostgreSQL port.~~ Decided 2026-11-20: compose publishes on 5432 (see §3).

**Raised 2026-11-20 during task 1.1, awaiting the user:**

16. **psycopg on this Windows machine.** Smart App Control blocks the `psycopg-binary` DLL. Options:
    - (a) Add `C:\Program Files\PostgreSQL\18\bin` to the user `PATH`. psycopg then uses its pure-Python implementation with PG 18's signed `libpq.dll`. Proposed for development; it depends on PG 18 staying installed.
    - (b) Run Django inside Docker (Linux, where the binary wheel works).
    - (c) Turn Smart App Control off. Not recommended: it is a system-wide security feature.
    Production (Linux containers) is unaffected, and `requirements` keep `psycopg[binary]`.
    **Update 2026-11-20 12:00:** the user asked for exact commands, and was given option (a) as the recommended fix.
    **Update 12:14:** option (a) applied; PG 18 `bin` is saved in the user `Path`. It takes effect only in newly started processes.
    **Update 12:27:** replaced in practice by the `.venv` `.pth` fix (§2), which needs no `PATH` or restart. The user asked about Docker. It would avoid the problem, but Django in Docker is Phase 6 scope; proposed to keep it native for now.
17. ~~`.env` still contains `DJANGO_ENV`.~~ Obsolete: the user deleted the old `.env` and will create a new one from `.env.example`.
19. **Proposed `architecture.md` wording fixes (from task 1.4; editing that doc is ask-first):**
    - §7 `key_prefix` says "first 8 chars of the key". It is the 8 hex characters after `nx_`, because the first 8 characters would always start with `nx_`.
    - §7 `from_email` says "email, nullable". It is stored as an empty string when unset.

    **Approved and edited 2026-11-26** (architecture.md §7).
18. `documentation/testing-strategy.md` was reformatted by `ruff format .` before `documentation/` was excluded. Only long lines in Python code samples were wrapped (e.g. §5.1 `conftest.py`, §5.2 Redis guard); the meaning is unchanged. The user can review it with their own `git diff`.
10. Redis during Phase 1: the test settings put the cache on Redis db 11 and include a flush guard, although nothing in Phase 1 uses the cache. Either start Docker Desktop, which Mailpit needs for acceptance criterion 2 anyway, or use `LocMemCache` until Phase 3.
    **Resolved 2026-11-25: option (a).** Docker Desktop and the compose `redis` container are running; the API tests pass with the guard active.
    **Update 2026-11-20 (task 1.2):** implemented as documented. Probed with a temporary `tests/api/` test (deleted afterwards): with Redis down, every api/integration/security/reliability test errors with `redis.exceptions.TimeoutError: Timeout connecting to server`, from the guard. **Decide before task 1.4's first API test:**
    - (a) start Docker Desktop and run `docker compose up -d redis` (proposed; Mailpit needs Docker anyway);
    - (b) LocMemCache, and disable the guard until Redis is needed.
11. ~~`Notification` fields for later phases: add `otp_challenge_id`/`expires_at` (Phase 3), `idempotency_key`/`request_fingerprint` (Phase 4) and `delivered_at` (Phase 5) in their own phases, or all now. Proposed: in their own phases. `provider_message_id`, `attempt_count` and `last_error_code` come now (FR-2.4).~~ Answered (a), in their own phases, 2026-11-26.
12. ~~Synchronous send in Phase 1: walk `PENDING → QUEUED → PROCESSING → SENT` inside the request (proposed: the state machine stays unchanged and `deliver()` stays identical to the Phase 2 task body), or add a `PENDING → PROCESSING` shortcut.~~ Answered (a), the full path, 2026-11-26; implemented in 1.7.
13. ~~`Notification.api_client` and `Notification.template` use `on_delete=PROTECT` (proposed; clients are deactivated, not deleted, and template versions are immutable).~~ Answered (a) and implemented 2026-11-26.
14. ~~`created_at` comes from the database clock (`db_default=Now()`), matching the lifecycle timestamps (proposed).~~ Approved and implemented 2026-11-20 (task 1.3).
15. ~~API contract details the docs leave open (proposed): GET responses don't echo `context`; list filter parameters are `status`, `kind`, `recipient`, `created_after` and `created_before`.~~ Answered (a) and implemented 2026-11-26.

**Raised 2026-11-26 during task 1.6, awaiting the user:**

20. ~~**Templates API timestamps.** `/api/v1/templates/` outputs `created_at` in `TIME_ZONE` (`2026-11-26T15:30:00+05:30`; checked), while architecture §10 says UTC and the notification endpoints now output `2026-11-26T10:00:00Z`. Proposed: switch `EmailTemplateSerializer` to `UTCModelSerializer` (a one-line change, plus a test). It changes a public response format, so it is ask-first.~~ Answered "IST ma" 2026-11-26: every API timestamp is IST instead (see §3).
21. ~~**Proposed `architecture.md` §7 wording (ask-first):** list the five `Notification` indexes as built; `last_error_code` is stored as `""` and returned as `null`; mark `otp_challenge_id`/`expires_at`, `idempotency_key`/`request_fingerprint` and `delivered_at` as arriving in Phases 3, 4 and 5.~~ Approved ("yes") and edited 2026-11-26.
22. ~~**Deeply nested JSON gives 500 (pre-existing; every JSON POST endpoint).** A 200 KB body nested 100,000 levels makes DRF's `JSONParser` raise `RecursionError`, which is not a parse error, so the handler answers `500 internal_error`. Verified at the parser level, not through an endpoint. Proposed fix: a JSON parser in `apps/core` that turns `RecursionError` into `400 validation_error`, with a test.~~ Approved ("yes") and fixed 2026-11-26 with a 32-level limit (see §3).

**Raised 2026-12-04 during task 1.7, awaiting the user:**

29. **"For email sending use this type of the functions"** (mid-task message, with the other project's `email_service.py` pasted again). Already done the same way: `SMTPProvider` builds the email with Django's `EmailMultiAlternatives` and sends it through `get_connection()` (item 27). Not adopted, because they clash with the rules or the approved plan, unless the user asks for a specific one: the in-process thread queue (jobs lost on restart; Celery in Phase 2), an `EmailLog` that stores the body (OTP plaintext in Phase 3), dict returns instead of exceptions, `str(e)` and recipients in logs and the DB, Django file templates per language, and `ALWAYS_CC_EMAILS` (NotifyX sends to one recipient; cc/bcc would be a PRD change). Possible later, if wanted: SMTP connection reuse across a batch (fits the Phase 2 worker), cc/bcc, per-language template versions.

**Raised 2026-12-08 during Phase 2, awaiting the user:**

31. ~~**The four new test files** (`tests/unit/test_celery_app.py`, `test_routing.py`, `test_retry_settings.py`, `tests/integration/test_queue_routing.py`). The user asked why they were created. Reason: rules.md golden rule 8, §2.1 and §10 (TDD, test first) are unchanged; the 2026-12-08 request removed only the per-phase test lists from phases.md, and whether to relax TDD too was left open (next steps item 4). Options: (a) keep them and keep TDD; (b) delete them and drop the TDD rule, which needs edits to rules.md, testing-strategy.md and prd.md (FR-9.4, NFR-Q1 to Q5), all ask-first. Nothing deleted until the user answers.~~ Answered 2026-12-08: delete them and remove every testing rule; the files were run once (31 passed) and deleted. See §3.
33. ~~**The Phase 1 test suite and its setup.** Still in the repo: `tests/` (612 tests; four of them still name `testing-strategy.md` in docstrings), `pytest.ini`, `config/settings/test.py` (with `tests.testapp`), the pytest packages in `requirements/development.txt`, the coverage settings in `pyproject.toml`, and phases.md Phase 1 lines 47, 50 and 51 that mention them. The user asked only for the md files and the four Phase 2 files, so these stay until they decide: (a) keep them as they are; (b) delete them all (ask-first: deletion, dependencies).~~ Answered 2026-12-08: keep them; Phase 1 tests are not deleted.
34. ~~**Locust load tests (Phase 6).** Kept in prd.md, architecture.md, phases.md 6.3, rules.md and `load_tests/README.md`, because the resume numbers in `benchmarks.md` come from them. Remove them too only if the user says so.~~ Answered 2026-12-08: keep them.
36. ~~**App image for task 2.4.** The `worker-otp` and `worker-bulk` compose services need an image with NotifyX's code and dependencies, but the Dockerfile is a Phase 6 task (6.1). Options: (a) a minimal development Dockerfile now (python:3.14-slim, `requirements/production.txt`, no gunicorn yet), grown into the Phase 6 one; (b) the stock `python:3.14-slim` image with the repo mounted and `pip install` at start (slow, no new file); (c) native Windows workers with `--pool=solo` until Phase 6 (no real prefork concurrency, so the isolation check is weaker). Proposed: (a). Not yet asked.~~ Answered 2026-12-08: (a); done in 2.4.
38. ~~**Flower (optional in 2.4).** Not added. It would be the `mher/flower` image (a new image) in a `dev` compose profile, or the `flower` package (a new dependency). Ask before adding.~~ Answered 2026-12-08: the user wants a queue dashboard, but only after all phases are complete; decide then. Don't add one before.
37. ~~**Fake provider latency.** Phase 2 acceptance 1 (`FAKE_PROVIDER_LATENCY_MS=2000`) and 2.5 (500 ms) need `FakeProvider` to sleep, but its fault injection is planned for Phase 4. Proposed: add only the latency now (setting already in architecture §13 and test.py), the failure rates stay in Phase 4. Not yet asked.~~ Approved ("go ahead") and done 2026-12-08.
39. **A new database connection for every task.** Celery's Django fixup closes every DB connection before and after each task unless `CELERY_DB_REUSE_MAX` is set (celery/fixups/django.py), so each task reconnects to PostgreSQL; from the Docker workers that goes through `host.docker.internal` to the Windows host. In the isolation check a 500 ms send took about 0.94 s per task and the OTP queue wait median was 2.6 to 2.9 s. Not needed for Phase 2 acceptance; fix and measure before the Phase 6 benchmarks (NFR-P2: OTP queue wait p95 < 1 s), for example with `CELERY_DB_REUSE_MAX`, psycopg connection pooling or the compose postgres service. Ask before changing.
    **Update 2026-12-12 (user: "item 39 fix karna start karo"):** fix written, not yet measured. `CELERY_DB_REUSE_MAX` (default 1000, `.env.example`) in `config/settings/base.py`, and `task_prerun.connect(close_old_connections)` in `config/celery.py`, so a broken or too old connection is still dropped before a task. Checked with Celery 5.7.0's fixup only: 10 simulated tasks close the connection 0 times with the setting and 20 times without. **Measured 2026-12-13** on the user's new machine (`C:\NotifyX - Notification System`, Docker Desktop 29.10.1, native PostgreSQL 17, fake provider at 500 ms, 8 bulk processes). `docker-compose.yml` now passes `CELERY_DB_REUSE_MAX` to the workers so a shell variable can override it. Drain of a ready backlog of 800 standard emails (workers stopped while the emails were created; time from the first claim to the last send; two runs each, a throwaway script, not kept): reuse off 76.8 s and 80.5 s (10.4 and 9.9 emails/s, about 770 and 805 ms per task); reuse on 54.8 s and 67.7 s (14.6 and 11.8 emails/s, about 550 and 680 ms per task). 0 failed in all runs. `isolation_check.py` itself was too noisy to compare (OTP queue wait median 1366 and 3812 ms off, 6636 and 615 ms on), because it creates the emails while the workers drain them and its "queue wait" includes the host's publish time. Noted, not claimed; the formal numbers are Phase 6.3.
    **New machine setup (same day):** the venv must be Python 3.14 (`.venv` at the repo root; the old `notifyX/venv` is 3.13 and fails on the models' annotations). Memurai, a Windows Redis service on 127.0.0.1:6379, must be stopped before the compose redis starts, or the API and the workers talk to two different brokers. `.dockerignore` now also excludes `**/venv/` (the image went from 671 MB to 382 MB).
40. ~~**Log lines carry no IDs until Phase 5 (raised by the Phase 2 recheck).** There is no `LOGGING` config: in the API process INFO records (`notification_created`, `notification_queued`) are dropped, and a WARNING prints only its message (`notification_publish_failed`, no notification ID); workers use Celery's format, so `email_sent`/`email_send_failed` show no ID or error code either. structlog is Phase 5 (phases.md 5.x). Options: (a) wait for Phase 5 and use `GET ?status=` meanwhile (now in the known-gap note); (b) a small stdlib `LOGGING` config with a formatter that prints the `extra` fields now, replaced by structlog in Phase 5. Not yet answered.~~ Answered (b) on 2026-12-08 and done (see §3).
41. **Local ports are open to the network (pre-existing, raised by the recheck).** Compose publishes Redis (no password), PostgreSQL and Mailpit on all interfaces (`6379:6379`, ...). Proposed: bind them to `127.0.0.1` (the API runs on the host; containers use service names). Security-adjacent, so ask-first. Not yet answered.
42. **The API's test render has no CPU limit.** Every POST test-renders the template in the API process; the sandbox does not cap CPU time, and only the worker's render is bounded (25/30 s task limits). Options for later: gunicorn's worker timeout (Phase 6) or a render budget. Noted, not urgent.
43. **Exceptions in the `on_commit` callback.** rules §5 says to catch exceptions inside the callback; §7.4 says publish callbacks catch broker errors. `publish()` catches broker errors only, so a database error there becomes a 500 after the commit (the row stays `PENDING`). Revisit with the Phase 4 outbox fast path.
44. **Later-phase notes from the recheck.** Redis has no `maxmemory` (0 = unlimited), so `noeviction` never triggers: size it in Phase 6. `TEST_REDIS_URL` is read by test settings but no longer documented (removed with the testing docs, user decision). The OpenAPI POST operation has no description and some component descriptions mention doc sections or phases: polish in 6.4. Celery beat (Phase 4) needs a writable schedule file (noted in phases.md 4.6).
45. ~~**Development OTP keys (Phase 3, to confirm).** When `.env` has no `OTP_HASH_SECRET` / `OTP_ENCRYPTION_KEY`, `development.py` derives both from `SECRET_KEY` (HMAC-SHA256 with separate labels), so the existing `.env` keeps working and the API and the Docker workers agree. Production has no fallback: `OtpConfig.ready()` refuses to start without real keys. architecture.md §13 still says "required"; write the dev fallback there if the user agrees, or the user adds both keys to `.env` (commands in `.env.example`) and the fallback is removed.~~ Answered 2026-12-09: "haan". Written into architecture.md D17 and §13.
46. ~~**Rate-limit design (Phase 3, to confirm).** `ClientRateThrottle` is a DRF throttle with scopes, but counts with redis-py (`INCR` + `EXPIRE NX` in one round trip, a fixed window) instead of DRF's `ScopedRateThrottle` on Django's cache, which keeps a list of every request time and reads then writes it (memory grows with the rate; parallel requests slip past). Trade-off: up to twice the rate across a window boundary. If Redis db 1 is down, requests are allowed and `throttle_unavailable` is logged (OTP endpoints answer 503 anyway). rules.md §3.1 says throttling uses Django's RedisCache backend; architecture §2 lists redis-py for rate limits. Default rates are proposals: notifications 6000/min, templates 300/min, otp_send 600/min, otp_verify 1200/min per client.~~ Answered 2026-12-09: "haan" (design and default rates). Written into architecture.md D18 and §8, rules.md §3.1.
47. ~~**System templates in the template API (FR-3.6, to confirm).** Every client can now use the system `otp_default` template (OTP emails; also `POST /notifications/` with `template: otp_default`, which needs `code` and `expires_in_minutes` in context), and a client's own `otp_default` overrides it. `GET /api/v1/templates/` still lists only the client's own templates, unchanged. Listing system templates there would change that API's output: the user's call.~~ Answered 2026-12-09: "abhi nahi, taaki purana output same rahe" (not now, so the old output stays the same). Written into architecture.md D19.
48. **Notes from Phase 3 (no action needed now).** OTP verification counts every attempt, right or wrong: attempts past `OTP_MAX_ATTEMPTS` are refused without a comparison and delete the challenge (so a client flooding its own challenge can kill it). A code whose delivery copy this worker can't decrypt (API and worker keys differ) fails as `unhandled_error`. If the database fails after the Redis challenge is created, the client gets 500 and the cooldown still runs (the orphan challenge expires; nobody has its code). The issue Lua script builds the previous challenge's keys itself: fine for this standalone Redis, not for Redis Cluster. The dev database now has the client `phase3-acceptance` and its test rows (acceptance run; its key was rotated and discarded).
35. ~~**Phase 1 tests that expect a synchronous send (raised 2026-12-08 while explaining 2.3).** Task 2.3 makes POST answer before the email goes out and removes `send_now()`, so these kept tests will fail: in `tests/api/test_notification_api.py`, `test_create_sends_and_returns_202_with_the_result`, `test_the_sent_email_is_the_rendered_template`, `test_a_failed_send_still_answers_202_and_get_shows_why` and `test_detail_returns_the_contract_fields`; both tests in `tests/security/test_delivery_privacy.py`; the two `send_now` tests in `tests/unit/test_deliver.py`. Proposed: update them to the new behavior (POST answers `QUEUED`; the send is checked by calling `deliver()`), and delete only the `send_now` tests with the function.~~ Approved 2026-12-08 and done in 2.3.
32. ~~**Publish order for task 2.3.** architecture.md §5.1 and §9 publish the task first, then move `PENDING → QUEUED`. A fast worker can run before the row is `QUEUED`: `deliver()` sees `PENDING`, does nothing, and the row then stays `QUEUED` forever. Proposed: move `PENDING → QUEUED` first, then publish (as `send_now()` does today); on a broker error, log a WARNING and leave the row `QUEUED` (the Phase 2 known gap; the Phase 4 outbox relay can still publish it). Also proposed: no Celery publish retries in the API (`task_publish_retry` off), because the default 3 retries with 2 s socket timeouts could hold a POST about 8 s while Redis is down. Needs an architecture.md §5.1/§9 wording edit (ask-first). Not yet asked.~~ Approved 2026-12-08 and implemented in 2.3 (see §3).

**Raised 2026-12-08 before Phase 2. Answered "option A" (Celery) the same day; see §3:**

30. **Phase 2 without Celery?** The user asked whether NotifyX can keep Redis but drop Celery, and pointed to their other project (`D:\BasTrustdesk - Halison`, read only, nothing changed there). That project has no Celery or Redis: an in-process `queue.Queue` with 2 daemon email threads per Gunicorn process (`notifier/services/email_service.py`), one daemon thread per job with a `BoundedSemaphore`, DB status and a heartbeat (`project/dashboard_jobs.py`), and Render cron jobs running management commands. Options given: (a) Celery as planned (recommended: the overview's goal and resume line are dedicated Celery worker pools); (b) a PostgreSQL queue (`SELECT ... FOR UPDATE SKIP LOCKED`) drained by a separate `run_worker --queue otp|bulk` process per pool, which meets FR-5.2/5.4 and NFR-R2 but needs edits to prd.md (FR-5.1, NFR-Q2), architecture.md (§9, D13, D14) and rules.md (§3.1, §6), all ask-first. In-process threads were ruled out: jobs are lost on restart or crash (NFR-R2), and there are no separate, independently scaled pools (FR-5.2, FR-5.4).

**Raised 2026-11-26 while explaining task 1.7. All six answered "haa" (the proposals) on 2026-12-04; see §3:**

23. **POST after the synchronous send.** Keep `202` and the same shape `{id, status, kind, created_at}`, with `status` showing the real result (`SENT` or `FAILED`), read again after `deliver()`. A failed send still answers 202, because the notification was accepted and stored; the reason is in `last_error_code` on GET. Proposed.
24. **Transient provider errors in Phase 1.** There are no retries until Phase 4, so a transient error (connection refused, timeout, SMTP 4xx) ends `FAILED` with its error code (e.g. `smtp_connection_error`). Phase 4 changes it to `PROCESSING → QUEUED` plus a retry. Proposed.
25. **ConsoleProvider and production.** `ConsoleProvider` writes the whole email to stdout (dev only), not through logging, because rules §8 forbids logging bodies. `production.py` refuses `EMAIL_PROVIDER=console` or `fake` with `ImproperlyConfigured`. Security-adjacent, so ask-first. Proposed.
26. **New setting `SMTP_TIMEOUT_SECONDS`** (default 10, rules §7.4): add to `.env.example` and architecture.md §13 (editing architecture.md is ask-first). Proposed.
27. **SMTPProvider internals:** build it on Django's mail classes (`EmailMultiAlternatives` + `get_connection(host=..., port=..., username=..., password=..., use_tls=..., timeout=...)`, as in the user's other project) instead of raw `smtplib`. The Transient/Permanent mapping sits on top; the exceptions are the same `smtplib` ones. Proposed (changes the earlier stdlib plan).
28. **Whose SMTP account sends the mail.** (a) One SMTP account for the whole system, in `.env` (`SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, `SMTP_USE_TLS=True`, `SMTP_USER`, `SMTP_PASSWORD`, `DEFAULT_FROM_EMAIL`): already covered by the 1.7 plan, only the names differ from Django's `EMAIL_*`. (b) Each API client stores its own SMTP host/user/password in the database ("bring your own SMTP"): a PRD/architecture change, security-sensitive (passwords encrypted at rest, never returned or logged), no delivery/bounce webhooks for SMTP clients (Phase 5 is SES-based), Gmail needs an App Password and rewrites `From` to the account. Proposed: (a) now; (b) only as a separate, later feature if wanted.

**Raised 2026-12-10 before Phase 4 (ask-first list, rules §2.3). All approved as proposed the same day ("Ab phase 4 ke baaki proposals approve karke start karo") and built; item 50's manual SES send stays open:**

49. **Dependency: boto3** (task 4.5). pip dry run in `.venv` (Python 3.14.5) on 2026-12-10 would install boto3 1.44.22, botocore 1.44.22, jmespath 1.1.0, s3transfer 0.19.3 and urllib3 2.8.0 (python-dateutil and six are already there). Pins would go into `requirements/base.txt`. Django is not involved; Python 3.14 support is known only from pip resolving it, not from an import check.
50. **AWS (task 4.5).** Verifying a sender and one recipient in the SES sandbox and one real send need the user's AWS account and credentials (AWS chain, never in the repo). Proposed: build `SESProvider` and its error mapping without touching AWS; the user does the console steps; the one manual send happens only after a separate yes. If there is no AWS account yet, that one checkbox stays open.
51. **Migrations.** New tables `OutboxEvent`, `NotificationAttempt`, `DeadLetter` (in `apps/notifications`, as architecture §7). `Notification` (already has committed migrations) gets `idempotency_key`, `request_fingerprint` and a unique `(api_client, idempotency_key)` constraint when not null.
52. **API contract: `Idempotency-Key`** (FR-2.3). Proposed: only on `POST /api/v1/notifications/`, not on OTP send (a repeated OTP send must issue a fresh code); optional header, at most 255 characters; same key and same body answers `200` with the original notification; same key and a different body answers `409 idempotency_conflict`; the fingerprint is a SHA-256 of the validated body; keys never expire (they live on the row).
53. **Retry policy and worker claim.** Build architecture §5.3 as written: OTP 3 retries, `1 s x 2^n` full jitter, cap 10 s, never past expiry; standard 5 retries, `30 s x 2^n`, cap 600 s; unexpected errors go to `FAILED` plus a dead letter with no retry. `enums.TRANSITIONS` already holds every Phase 4 transition (checked 2026-12-10), so the state machine table does not change; `deliver()`'s claim grows to also take a `PROCESSING` row older than the 60 s lease.
54. **Security-sensitive code: the OTP delivery path.** `deliver_otp()` gets retries (never past `expires_at`), attempt rows and an outbox event for the OTP notification; OTP dead letters are never replayed. No change to hashing, encryption or verification.
55. **Fake provider send records in Redis** (task 4.6, `fake:sends`). The docs name the key but not the database. Proposed: Redis db 1 (cache), development and load tests only.
56. **Order and old items.** Proposed order: 4.1, 4.2, 4.3, 4.4, 4.6, then 4.5 (SES last, because it waits on AWS). Item 43 (exceptions in the `on_commit` callback) gets fixed inside 4.1. Items 39 and 41 stay open and do not block Phase 4. New compose services `outbox-relay` and `beat` are local Docker, allowed without asking.

57. **Answered 2026-12-10: "Abhi Gmail, SES baad mei".** Gmail now, SES later: task 4.5 stays in Phase 4, done last (items 49 and 50 stay open). The worker SMTP values were made overridable the same day (`WORKER_SMTP_*`, see §3). Original item: **Gmail SMTP for real sends** (user, 2026-12-10: "gmail ka smtp password use karunga chalega na?"). `SMTPProvider` supports it (item 28, `.env.example` lines 63 to 65; needs a Google App Password). Gap found: the compose workers hardcode `SMTP_HOST: mailpit`, port 1025, no TLS and empty `SMTP_USER`/`SMTP_PASSWORD` (docker-compose.yml lines 34 to 39), and since Phase 2 only the workers send, so Gmail values in `.env` have no effect today. Proposed: make those five worker values overridable (`WORKER_SMTP_*`, default Mailpit). Open: whether Gmail replaces SES (then task 4.5 and items 49 and 50 are dropped or deferred, and Phase 5 webhooks, which are SES-based, need a rethink) or is only for development. Not yet answered.

**Raised 2026-12-10 while building Phase 5, awaiting the user:**

74. **Fixed 2026-12-10 (user: "Haan, fix karo"); see the work log.** Bug found 2026-12-10: a refused SMTP login is reported as `smtp_connection_error` and retried. Gmail answered the worker's login with `535 5.7.8 Username and Password not accepted` and then closed the connection. `smtplib.login()` (called by Django's SMTP backend) tries the next AUTH mechanism after a refusal, hits the closed connection and raises `SMTPServerDisconnected`, which `classify_smtp_error()` maps to the transient `smtp_connection_error`. So wrong credentials are retried 5 times and then dead-lettered, instead of failing once as `smtp_auth_failed`. Proposed fix in `SMTPProvider`: open the connection without credentials, then authenticate with one mechanism only (`PLAIN`, else `LOGIN`), so the server's own answer is what gets classified.

73. **Found when the monitoring containers started (2026-12-10), built this way, to confirm.** (a) Grafana's host port is 3030 (`GRAFANA_PORT`), because 3000 belongs to another project's container on this machine (`autoclip-app`). (b) The API scrape target is `host.docker.internal:8001`, because port 8000 is used by another Django project's `runserver` here; `development.py` adds `host.docker.internal` to `ALLOWED_HOSTS` (development only), without which Prometheus got `400`. (c) celery-exporter 0.12.2 measures a queue with `LLEN <queue>` only, so with broker priorities it showed 0 for a bulk backlog of 300; NotifyX now has its own gauge `notifyx_queue_length`, set by the relay from all priority lists. (d) Series are created at 0 at process start, because the first 10 OTPs after a quiet start were invisible to `rate()`.

69. **Existing log call sites were not rewritten.** rules §8 says to use `structlog.get_logger`. The 8 modules that call `logging.getLogger(__name__)` with `extra={…}` were left as they are and routed through the same structlog chain (`ProcessorFormatter` with `ExtraAdder`), because the kept tests read these records through pytest's caplog. rules §8 now names both ways. To confirm.
70. **No database metrics.** django-prometheus's database backend wrapper (`django_prometheus.db.backends.postgresql`) was not adopted: it replaces the `ENGINE`, and this machine already runs psycopg in a special way (the `.pth` fix). HTTP metrics are in. To confirm, or to try the wrapper.
71. **`/metrics` on the API is open** (no API key), like the docs; it shows counts by kind, outcome and error code, never IDs or addresses. Production exposure is a Phase 6 decision (rules §9 says it must not be public). The log-context bind added to `ApiKeyAuthentication` is one line after a successful authentication (security-sensitive file, no behaviour change). To confirm.
72. **Notes from Phase 5 (no action needed now).** The monitoring images were pulled and started on 2026-12-10: the three tags exist, and celery-exporter's `--broker-url` flag and port 9808 are right. The three monitoring containers were left running (`restart: unless-stopped`); stop them with `docker compose --profile monitoring stop celery-exporter prometheus grafana`. Grafana logs two harmless errors at start (no `plugins` and `alerting` provisioning folders). Prometheus scrapes the API at `host.docker.internal:8000`; the API has run on 8001 before. Multiprocess metric files live in each container's `/tmp/prometheus` and are not wiped on a restart of the same container, so counters continue. The redaction masks any string value that is exactly six digits, so a six-digit string that is not an OTP is hidden too (numbers are not).

**Raised 2026-12-10 before Phase 5 (ask-first list, rules §2.3). Approved the same day ("Haan, start karo") and built:**

64. **Dependencies.** pip dry run in `.venv` on 2026-12-10: structlog 26.1.0 (no dependencies on Python 3.14; classifiers list 3.14), prometheus_client 0.26.0 (no dependencies; 3.14 listed), django-prometheus 2.5.0 (requires `Django!=5.0.*,<6.1,>=4.2`; classifiers list Django 6.0 and Python 3.14). All three go into `requirements/base.txt`. Nothing installed yet.
65. **Docker images** (newest version tags on Docker Hub on 2026-12-10, to be pinned): `prom/prometheus:v3.16.0`, `grafana/grafana:13.3.3`, `danihodovic/celery-exporter:0.12.2`. Proposed: Prometheus (9090) and Grafana (3000) published on `127.0.0.1` only; the Grafana admin password comes from a new `.env` variable the user sets.
66. **API contract.** New `GET /api/v1/analytics/?from=&to=` (range at most 31 days, per client, throttle scope `analytics`): counts by status and kind, failure rate, average and p95 queue wait and end-to-end time by kind, retry and dead-letter counts. Delivery, bounce and complaint rates are left out, because without SES there are no such events. `GET /api/v1/notifications/{id}/` gains an `attempts` list (number, outcome, error code, duration, times); the list endpoint stays as it is. A new app `apps/analytics` (startapp).
67. **Settings and routing.** `LOG_FORMAT` (`console` or `json`); `PROMETHEUS_MULTIPROC_DIR`; `CELERY_WORKER_SEND_TASK_EVENTS` and `CELERY_TASK_SEND_SENT_EVENT` on (celery-exporter needs them); a `/metrics` endpoint on the API and a metrics port on the workers, open on the local stack (production exposure is Phase 6).
68. **Deferred with SES:** task 5.1, the SES parts of 5.2 (`ses_events.py`, correlation, `DELIVERED`/`BOUNCED`, `delivered_at`, `prune_raw_payloads`) and acceptance criteria 1 to 3. Acceptance 4 (Grafana during a smoke run) and 5 (no code, key or unmasked recipient in the logs of an OTP flow) stay.

63. **SES in the planning docs (raised 2026-12-10 after the removal).** prd.md (FR-6.6 "Amazon SES in production", Phase 5 webhooks) and architecture.md (§2, §5.4, D12, D13, §12.1 `ses.py`, §13 `AWS_REGION`) still plan SES. With Gmail SMTP there are no delivery or bounce events, so Phase 5's `DELIVERED`/`BOUNCED` tracking has no source. To decide before Phase 5: keep SES as a later option, or rewrite those parts for SMTP only. Phase 4 was marked done with 4.5 deferred on 2026-12-10 (user decision). The SES question for Phase 5 is not yet answered.

**Raised 2026-12-10 while building Phase 4. Items 58 to 61 confirmed by the user the same day ("Haan, confirm") and written into architecture.md as D20 to D23:**

58. **Outbox publishers reserve instead of holding a lock.** architecture §9 read as: select `FOR UPDATE SKIP LOCKED`, publish, mark. Built as: the same select in a short transaction that moves `available_at` 30 s ahead, then publish outside any transaction, then mark. Reason: rules golden rule 7 (no network call inside a transaction). Cost: if a publisher dies between publishing and marking, the event is published again after 30 s (a no-op for the worker).
59. **Recovery of lost tasks (`STALE_QUEUED_SECONDS`, default 900 s, new setting).** phases.md 4.6 lists only stale `PROCESSING` rows. Acceptance run 1 showed the other case: a task published in the second Redis stopped was lost by the broker, and a killed worker takes its prefetched tasks with it (Redis hands them out again only after the 1 hour visibility timeout). `recover_stale_processing` therefore also gives a `QUEUED` row older than the setting, with no outbox event in that time, a new outbox event. Under a backlog deeper than 15 minutes this publishes one extra no-op task per waiting email per 15 minutes.
60. **Attempt outcome `CANCELLED` and the empty outcome.** architecture §7 listed four outcomes. Added `CANCELLED` (an OTP that expired or was superseded after the claim) and the empty value (send running, or worker died).
61. **A send whose worker keeps dying is dead-lettered** by the recovery task once its attempts are used up (reason `RETRIES_EXHAUSTED`, error `lease_expired`), so a message that kills its worker can't loop for ever. Not in the docs before.
62. **Notes from Phase 4 (no action needed now).** The four background containers now run on the user's Gmail SMTP account: any notification created on the dev stack is really emailed (the reliability script refuses unless the workers answer with the fake provider). `fake:sends` in Redis db 1 holds the counters of the acceptance runs (about 2,400 fields; delete with `FakeProvider().reset()` if wanted). The dev database has the client `reliability-check` and about 3,400 test rows from the runs. The `STALE_QUEUED_SECONDS` republish does not re-check for a recent event under the row lock (one beat instance, so one recovery task at a time). SES error codes were mapped from the SES v2 API's documented errors and checked only with botocore's Stubber, never against AWS. Idempotency keys never expire.

The user asked (2026-11-20) for an explanation of the notification model and an implementation plan, and will approve before implementation starts.

**Product open questions:** see [prd.md §13](prd.md#13-open-questions) (third queue, retention, cloud target, suppression list, List-Unsubscribe).

## 5. Next steps

1. ~~The user commits task 1.8 + Phase 1 completion, restarts `runserver` and opens http://localhost:8000/api/docs/. Item 29 stays open (not blocking).~~ Superseded: Phase 1 was committed by the user; the open commit is now Phase 2.
1a. ~~Commit task 1.7~~ done by the user 2026-12-04 (`0ccb72b`, pre-commit hooks passed).
2. ~~Task 1.7~~ done 2026-12-04: providers (`EmailProvider`, `ConsoleProvider`, `SMTPProvider`, `FakeProvider`, `registry.get_provider()`), the `fake_provider` fixture, and a synchronous `deliver()` that walks `PENDING → QUEUED → PROCESSING → SENT`/`FAILED` through `transition()` (item 12). The plan was explained on 2026-11-26; its decisions (items 23–28) were approved on 2026-12-04. Start when the user says so.
3. ~~Phase 2 ✅ done 2026-12-08; Phase 3 when the user says so.~~ **Phase 3 ✅ done 2026-12-09** (items 45 to 47 answered the same day). Next: the user commits Phase 3; then Phase 4 (reliability: outbox, retries, dead letters, stale-lease recovery) when the user says so. Its first ask-first items will be listed before any code.
3d. **Phase 6.3 started 2026-12-13** (user: 6.3 first, then 6.4; "Locust shuru karo"). Built: `locust==2.48.0` and its pins in `requirements/development.txt`; `load_tests/setup_load_test.py`, `locustfile.py` (scenarios 0, a, b, c; user tiers 1 to 7 asked by the user: 0-500, 500-1000, 1000-2000, 2000-3000, 3000-5000, 5000-7500, 7500-10000; a fake-provider probe before any load) and `measure.py`; `load_tests/README.md`. Trial runs only, noted, not claimed: scenario 0 (100 OTP, 10 users) 0 failed, OTP queue wait p50 21 ms and p95 906 ms; scenario a cut to 1,000 bulk + 10 OTP (50 users) 0 failed, 0 duplicates. Found: `runserver` can't serve the tiers (500 users exhausted PostgreSQL's 100 connections, 67% of requests failed), so tiers and scenario c need the API on gunicorn (6.1). **Scenario b setup, same day:** `worker-shared` in `docker-compose.yml` (profile `shared-pool`; 12 processes on `otp,bulk,maintenance`, prefetch 4). Trial, noted, not claimed: 800 bulk + 20 OTP, 50 users, fake provider at 500 ms, API on `runserver` with `DB_CONN_MAX_AGE=0`, two runs each, 0 failed and 0 duplicates in all four, bulk backlog median about 300 when an OTP was queued. OTP queue wait p50 / p95: dedicated 1388 / 3701 ms and 731 / 2647 ms; shared 6045 / 8645 ms and 3714 / 6025 ms. Bulk sent per second: dedicated 10.3 and 11.6; shared 13.0 and 14.6 (12 processes instead of 8). The dedicated OTP wait is still above the 1 s target here because the laptop is saturated (API median about 1.8 s) and "queue wait" starts before the API's publish; with the API unloaded the same setup gave p50 23 ms. An earlier shared run on an API that kept its connections failed 10.6% of its requests ("too many clients already") and is not counted. Still to do in 6.3: scenario d, the formal runs (3 per scenario) and `documentation/benchmarks.md`. Open question to the user: keep Locust's pins in `development.txt` or move them to a `requirements/loadtest.txt`. phases.md 6.3 is not yet updated for the tiers. **2026-12-14:** the gunicorn image and the compose `api` service exist (work log), so the tiers and scenario c are no longer blocked; they have not been run on it yet, except the two scenario c trials of 2026-12-14 (work log). New open point: the API's latency is about 130 ms per request even without load, which caps 4 x 4 threads near 82 requests/s. Cause found the same day (work log): 14 SQL statements per request, each about 3 ms slower from a container to the host's PostgreSQL than inside the Docker network. `docker-compose.bench.yml` now moves the benchmarks to the compose PostgreSQL: one request alone fell from 112 to 37 ms, but the throughput under 100 users stayed near 75 to 78 requests/s; that limit was explained the same day on a quiet machine (work log): the API is CPU-bound at about 80 requests/s on 4 gunicorn processes, and Locust's keep-alive connections spread unevenly over the processes.
3c. **Phase 5 ✅ done 2026-12-11** (built 2026-12-10; the user confirmed the Grafana dashboard). Still open: confirmation of items 69 to 71 and 73; the user commits Phases 3, 4 and 5. Next: Phase 6 (production readiness) when the user says so; its ask-first items are listed before any code.
3b. **Phase 4 built and accepted 2026-12-10.** Next: the user commits Phases 3 and 4; the manual SES send when AWS is available; then Phase 5 (monitoring and tracking: structlog, Prometheus metrics, SES/SNS webhooks, analytics) when the user says so. Phase 5's webhooks are SES-based, so with Gmail SMTP there is no `DELIVERED`/`BOUNCED` status until SES is in use.
3a. ~~1.8 and the Phase 1 acceptance run~~ done 2026-12-04; Phase 2 done 2026-12-08 (item 3).
4. ~~Open (asked 2026-12-08): the TDD rule (rules.md golden rule 8, §2.1, §10) and prd.md FR-9.4 / NFR-Q1–Q5 still require tests at every layer. Whether to relax them too is the user's call; prd.md edits are ask-first.~~ Resolved 2026-12-08: all testing rules removed; test files are temporary (§3).

## 6. Work log

Newest first. Changes found by the repository scan are marked **Manual change (detected by scan)**.

### 2026-12-15: Phase 6.4 part B, README.md

**Asked:** "Pehle README (B)" (README before the schema polish).

**Scan:** no file newer than memory.md; nothing changed by hand.

**Changes**
- New `README.md` at the repository root: overview, features, mermaid architecture diagram, quick start on Docker Compose (`.env`, `postgres redis mailpit`, the `migrate` profile, `api` + workers + relay + beat, `create_api_client` through `docker compose run`), API usage with curl (templates, notifications with `Idempotency-Key`, status, OTP send and verify, analytics, error envelope), design decisions, measured results and NFR verdicts copied from benchmarks.md §1, a claim → evidence table, "Not built yet", docs index.
- phases.md 6.4: README line gets a note; not ticked, waiting for the user's review.

**Defaults taken (the three open questions were not answered):** SES shown as "deferred"; health endpoints not documented, only listed as open; API docs and `/metrics` described as open on the local stack, production exposure "to be decided".

**Checked:** every relative link and anchor in the README resolves (throwaway script, deleted); no em-dash; `docker compose config --services` lists every service the README names. Not checked: the quick start end to end on a clean machine (Phase 6 acceptance 1, needs 6.1).

**Open:** user review of the README; part A (schema polish); the three decisions above.

### 2026-12-15: Phase 6.4 implementation plan (plan only, no code changed)

**Asked:** "phase 6.4 ke liye saare implementation plan dijiye".

**Scan:** no file newer than memory.md; nothing changed by hand.

**Found (current state of the API docs):**
- `manage.py spectacular --validate` gives 0 warnings; 7 paths documented.
- Only success responses are documented (200, 201, 202). No 400, 401, 404, 409, 422, 429 or 503, and no error envelope component.
- No request or response examples anywhere.
- Auth scheme `ApiKeyAuth` exists (`apps/clients/schema.py`); SPECTACULAR_SETTINGS has only a short description.
- Some schema descriptions still mention "architecture.md §10" and "Phase 3" (item 44).
- No `README.md` in the repository.

**Plan given in chat (nothing built yet):**
- A: schema polish. Shared error envelope serializer and per-endpoint error responses; examples for every endpoint; descriptions without doc or phase references; auth scheme text; tags with descriptions; check with `spectacular --fail-on-warn --validate`.
- B: `README.md` at the repository root. Overview, mermaid architecture diagram, quick start, API usage with curl, design decisions, measured results that link to benchmarks.md or a phase acceptance check (rules §12, Phase 6 acceptance 5).
- Open decisions asked: docs exposure in production (`/api/docs/` open since 1.8), README claims for SES (deferred) and the missed NFR-P1 and NFR-P4, health endpoints in the README before 6.2 exists.

### 2026-12-16: Commit blocked by `check-yaml` on `docker-compose.bench.yml`; hook split

**Asked:** the user's `git commit` failed (pasted output and a screenshot: 19 files staged) and `git push` said "Everything up-to-date".

**Cause:** the pre-commit hook `check-yaml` loads YAML with a plain loader, which does not know Compose's tag `!override` (`docker-compose.bench.yml` line 35, `ports: !override`): "could not determine a constructor for the tag '!override'". The hook failed, so no commit was made, so there was nothing to push.

**Changed:** `.pre-commit-config.yaml`: the existing `check-yaml` hook now excludes `docker-compose.bench.yml`; a second `check-yaml` entry with `--unsafe` (syntax only) covers just that file. Every other YAML file keeps the strict check. `--no-verify` was not used or suggested (rules.md §2.4). The `!override` tag stays: without it the benchmark PostgreSQL would also publish port 5432 and clash with the native service.

**Ran:** the hook's own module from pre-commit's environment (no git): the result is in the chat reply of this request; `docker compose -f docker-compose.yml -f docker-compose.bench.yml config -q` exit 0. The assistant ran no git command; the user commits again (`git add .pre-commit-config.yaml`, then the commit).

### 2026-12-16: The check for "is Redis back" moved to a background thread

**Asked:** "Haan, karo": make the request that tried Redis after every pause (about 12 s) short as well.

**Changed (`apps/core/redis.py` only, plus wording in `config/settings/base.py`, `.env.example`, architecture.md §13):**
- `may_use()` never lets a caller try a paused server any more. When the pause has passed it renews it and starts one daemon thread (`redis-down-check`) per server, which sends one PING on a connection of its own (`_answers()`, 2 s socket timeouts). An answer ends the pause (`mark_up`); no answer changes nothing and the next check starts after the renewed pause. Never two checks for one server at once; a check that crashes frees its slot.
- "No answer" is what `guard()` already treats as down: redis-py's `ConnectionError` (which includes a refused login and a server still loading) and `TimeoutError`.
- `mark_down()` does nothing when `REDIS_DOWN_PAUSE_SECONDS` is 0 (off; the test settings).
- Chosen instead of a time limit on the name lookup inside the request: the lookup can't be bounded from outside redis-py, a thread can simply wait for it.

**Tests (temporary, rules.md golden rule 8):** `tests/unit/test_tmp_redis_pause.py`, 19 tests: no request tries after the pause, one background check per pause; an answered check ends the pause; 50 unanswered checks in a row, then found again at once; a hanging check never starts a second; a crashing check frees the slot; a real thread ends the pause; which errors count as "no answer"; per server, not per database; 0 turns it off; `guard` and the three users (rate limiter asks Redis once in six requests across a pause, OTP store, outbox fast path). One expectation of the assistant's was wrong at first (redis-py's `AuthenticationError` is a `ConnectionError`); the docstring and the test were corrected. Result with the kept suite: `631 passed in 27.07s`. File deleted. `ruff check .`, `ruff format --check .`, `manage.py check` clean.

**Measured (throwaway API container and Redis, one process, one request every 0.5 s; removed afterwards):** Redis stopped for 36 s: 47 requests, 1 slower than 1 s (the first, 11.75 s, `202` `PENDING`), the other 46 in 0.01 to 0.04 s (emails `202` `PENDING`, OTPs `503`). Redis started again: the first request, about 1 s later, was `202` `QUEUED` in 0.05 s; 26 requests, none slow, every OTP `202`. Before any pause every request took 16 to 26 s; with the first version of the pause one request per 5 s took about 12 s.

**Left as it is:** image `notifyx-app:dev` rebuilt, the five development containers recreated on it; Docker Desktop was started by the assistant; `notifyx-postgres-1` stopped.

**Not done / limits:**
- The first request of each process that meets the outage still waits about 12 s (two name lookups in the rate limiter). With 8 gunicorn processes that is up to 8 slow requests per outage.
- After Redis is back, a process notices within about one pause (5 s) plus the check; until then its OTP requests still answer `503` and its emails wait for the relay. The exact time was not measured (one observation: normal after about 1 s).
- Not measured under Locust; scenario D's Redis runs not repeated; "Redis refuses connections" still not run.
- About 150 notifications of the runs `redisprobe`, `redispause` and `redispause2` stay `PENDING` or `QUEUED` in the benchmark database.

### 2026-12-15: Pause after a Redis failure (`REDIS_DOWN_PAUSE_SECONDS`), all three uses

**Asked:** why the pause is needed in all three places, whether it can get stuck forever (both explained), then "Haan, teeno jagah pause laga do". The rate limiter and the OTP store are ask-first code; this is the user's go-ahead.

**Manual change (detected by scan):** some files now have Windows line endings (CRLF) although the assistant wrote them with LF: counted byte by byte, `documentation/memory.md`, `documentation/phases.md`, `docker-compose.yml`, `requirements/production.txt`, `load_tests/locustfile.py`, `load_tests/measure.py` and `apps/core/redis.py` are CRLF; `documentation/benchmarks.md`, `load_tests/bench_stack.py` and `manage.py` are LF. `load_tests/locustfile.py`, `load_tests/measure.py`, `requirements/production.txt` and this file carry the time 12:18 on 2026-12-15 without an edit by the assistant at that time. Most likely a git operation by the user (the assistant runs no git). Content unchanged as far as checked. The assistant's scripts now keep a file's line endings. The computer restarted at 12:19:14 on 2026-12-15, in the middle of the first measurement; Docker Desktop was started again by the assistant.

**Changed:**
- `apps/core/redis.py`: `may_use(url)`, `mark_down(url)`, `mark_up(url)`, the context manager `guard(url)` and `RedisPaused` (a `redis.ConnectionError`). State per process and per server (host, port), so the three databases share it. The pause is a `time.monotonic()` value, never a flag; when it has passed, exactly one caller tries Redis, and if that caller never reports, the entry just runs out again.
- `apps/clients/throttles.py`: the Redis round trip runs in `guard(REDIS_CACHE_URL)`; during the pause the request is allowed without a call and without a log line (the failure that started the pause is logged as before). Rate limiting was already off while Redis is down; that is unchanged.
- `apps/otp/store.py`: `_errors_as_unavailable()` (every Redis call of the module) runs in `guard(REDIS_OTP_URL)`: `ServiceUnavailable` (503) at once during the pause. This also applies in the OTP worker.
- `apps/notifications/outbox.py`: `dispatch()` skips the fast path while `may_use(CELERY_BROKER_URL)` is false, marks the server down on a broker error and up after a publish. The relay is unchanged. `OUTBOX_FAST_PATH_PAUSE_SECONDS` stays.
- Settings: `REDIS_DOWN_PAUSE_SECONDS` (default 5, `0` = off) in `config/settings/base.py`, `.env.example`, architecture.md §13; `0` in `config/settings/test.py`, so a test that simulates a failure does not make later tests skip Redis.
- Image `notifyx-app:dev` rebuilt; the five development containers recreated on it.

**Tests (temporary, rules.md golden rule 8):** `tests/unit/test_tmp_redis_pause.py`, 16 tests: the pause ends by time; only one caller tries after it; 50 pauses in a row without any report never get stuck; a failed try renews it; state per server, not per database; `0` turns it off; `guard` starts the pause on `ConnectionError` and `TimeoutError`, not on `ResponseError`; the rate limiter asks Redis once and then allows without asking (one WARNING, not three); the OTP store answers `ServiceUnavailable` without a call; the outbox fast path skips. Result: 16 passed; with the kept suite `628 passed in 25.96s`. File deleted. `ruff check .`, `ruff format --check .` and `manage.py check` clean.

**Measured (throwaway API container with its own throwaway Redis, one process, one request every 0.5 s; removed afterwards):**
- Redis stopped: the first request 12.22 s (`202`, `PENDING`), then nine requests in 0.01 to 0.05 s (emails `202` `PENDING`, OTPs `503 service_unavailable`); after the 5 s pause one request 11.84 s, then fast again.
- Redis started again: the first request 0.18 s, every email `202` `QUEUED` and every OTP `202` from the first request on.
- Before the change every request took 16 to 26 s (entry below).

**Not done / limits:**
- One request per pause and process still waits about 12 s (the name lookup, twice, because of `REDIS_RETRY_ATTEMPTS` = 1). Bounding the lookup itself is open.
- Measured with one process and one request at a time, not under Locust; scenario D's Redis runs were not repeated.
- The case "Redis refuses connections" was still not run.
- About 80 notifications of the runs `redispause` and `redisprobe` stay `PENDING` or `QUEUED` in the benchmark database.
- The pause is not yet described in architecture.md §8 beyond the settings table.

### 2026-12-15: Why requests hang while Redis is stopped (investigation, no code changed)

**Asked:** explain exactly what happens when Redis is down and the API does not fail fast.

**How:** a throwaway API container (`docker compose run` on the benchmark files, benchmark database) pointed at its own throwaway Redis container (`nx-redis-probe`), so the development Redis was never touched. One Python process timed each step with Redis up, then again after `docker stop` of the probe. Both containers and the script removed; `notifyx-postgres-1` stopped again. 16 notifications of the run `redisprobe` stay `QUEUED` or `PENDING` in the benchmark database (their tasks went to the removed Redis or were never published).

**Measured (one process, one request at a time):**

| Step | Redis up | Redis stopped |
|---|---|---|
| Name lookup of the Redis host (`getaddrinfo`) | 0.01 s | 7.8 s, then "Name or service not known" |
| One command on the rate-limit Redis (db 1) | 0.01 s | 7.7 to 11.9 s, `ConnectionError` |
| One command on the OTP Redis (db 2) | below 0.01 s | 7.7 s, `ConnectionError` |
| Celery publish (`send_task`) | 0.05 s | 3.9 to 8.0 s, `OperationalError` |
| `POST /notifications/` | 0.04 s | 16 to 26 s, still `202` |
| `POST /otp/send/` | 0.05 s | 15.5 s, `503` |

**Cause:** the existing limits bound sockets, not name resolution. `REDIS_SOCKET_TIMEOUT_SECONDS` (2 s), the broker's `socket_timeout` and `socket_connect_timeout` (2 s) and `CELERY_TASK_PUBLISH_RETRY = False` never come into play, because the client fails before it has an address: Docker's DNS drops the name of a stopped container, and each lookup of the missing name takes about 4 s (two in a row in the plain `getaddrinfo` call above). A notification request makes several: the rate limiter (connect plus `REDIS_RETRY_ATTEMPTS` = 1 retry), then the fast-path publish, and more inside kombu. `OUTBOX_FAST_PATH_PAUSE_SECONDS` (5) does not help, because every request takes longer than the pause, and it covers only the publish, not the rate limiter or the OTP store. Nothing is lost: the request still answers `202` and the outbox keeps the email.

**Limits of this finding:** it is the failure `docker stop` produces (the name disappears). A Redis that refuses connections, or a host that does not answer, should be bounded by the 2 s timeouts; neither was run. The 35 to 37 s of the scenario D runs fit: about 20 s per request, queued behind other requests on 6 threads.

**Options, none started (rate limiter and OTP code are ask-first, rules.md §2.3):**
1. A short per-process "Redis is down" pause for all three uses, like the fast path's: after a connection error skip Redis for a few seconds (rate limit: allow; OTP: `503` at once; publish: leave it to the relay). One slow request per process and pause, instead of every request.
2. Bound the lookup itself (resolve with a time limit, or connect by a cached address).
3. Lengthen `OUTBOX_FAST_PATH_PAUSE_SECONDS` only: covers the publish, not the other two.
4. In scenario D, also inject the fault as a refused connection or a paused container, to record the bounded case.

### 2026-12-15: Scenario D recorded; task 6.3 complete

**Asked:** "Haan, chalao": the recorded scenario D runs, three per fault.

**Ran:** nine Locust runs through a temporary driver in the session's scratch folder, 60% CPU cap, dedicated pools, 3,000 bulk + 30 OTP, 40 users, provider latency 100 ms, each followed by `measure.py --json`. On battery, no standby (keep-awake requested), host CPU 17 to 65% before the runs. Docker Desktop had to be started first.
- `fd-transient-1` to `-3` (`up --transient-rate 0.2 --retry-backoff-max 30`): 0 failed requests; 9,089 of 9,090 `SENT`; 1,807 retried, 1,806 of them sent (99.94%); 1 dead letter (`RETRIES_EXHAUSTED`, six failed attempts in a row); 0 duplicates. OTP queue wait p95 1015, 768, 459 ms.
- `fd-redis-1` to `-3` (`up --retry-backoff-max 30 --stale-queued 60`, `--fault redis --fault-after 20 --fault-for 30`): 2 failed requests (OTP, `503`); 9,088 of 9,088 accepted `SENT`; 0 unpublished events, 0 dead letters, 0 duplicates. Requests waited up to 35 to 37 s and the API's CPU was near 0% during the outage. 54, 30 and 15 emails were published later than 1 s, at most 32.8 s after they were accepted.
- `fd-worker-1` to `-3` (`--fault worker --fault-after 20 --fault-for 10`): 0 failed requests; 9,090 of 9,090 `SENT`; 4 retried in one run; 0 dead letters, 0 duplicates. OTP queue wait p95 18, 36, 19 ms; bulk queue wait p95 14 to 17 s; slowest emails 107, 78 and 16 s.

**Changed:** `documentation/benchmarks.md` (§4.7 scenario D, summary, targets, §7, §8); phases.md 6.3: scenario D, "Measure" and "Record" ticked, evidence under acceptance 3. Task 6.3 is complete.

**Reading:** no accepted notification was lost or sent twice under any of the three faults. NFR-P5 stays open: the runs give accepted-to-published, not the relay's lag after Redis is back. New finding: during a Redis outage the API does not fail fast (requests hang for half a minute).

**Left as it is:** development stack back (`bench_stack.py down`); `notifyx-postgres-1` stopped, about 240,000 notifications in its volume.

**Open:** NFR-P5; the API's behaviour while Redis is down; NFR-P1 and P4 (the 14 statements per request, logging, more processes); the user's commits; the rest of Phase 6 (6.1 full compose, 6.2 health endpoints, 6.4 README and API docs, 6.5 CI, 6.6 deployment).

### 2026-12-14: A and B with a backlog recorded; scenario D built and tried

**Asked:** "Haan, chalao" (A and B again at 500 ms), "build scenario D when the runs finish", "check why fa500-2 was slow", "charger is in, let the runs go on", and whether to commit first (answered: yes, in two commits; the assistant runs no git).

**Why `fa500-2` was slow:** Windows put the laptop into Modern Standby during the run (System event log, Kernel-Power 506/507: 17:12:16 to 17:28:20, 17:32:02 to 17:34:42); it was on battery (Balanced plan). `fa500-1`'s drain and the earlier `fc40-1` (16:37:30 to 16:40:16) were hit too. No container restarted. The app's keep-awake was requested for the session (`request_keep_awake`, no setting changed); the user plugged the charger in at about 17:45. No standby after 17:35.

**Recorded (benchmarks.md §4.6, §5), 60% cap, 10,000 bulk + 100 OTP, provider latency 500 ms, backlog about 3,000 when an OTP was queued:**
- A, dedicated pools (`fa500-3`, `-4`, `-5`): OTP queue wait median p50 19 ms, p95 131 ms (runs: 29, 131, 577 ms); bulk sent 14.4/s.
- B, shared pool (`fb500-1` to `-3`): OTP queue wait median p50 1666 ms, p95 1869 ms (runs: 1837, 1869, 2160 ms); bulk sent 21.8/s.
- All 60,600 notifications `SENT`, 0 retried, 0 dead letters, 0 duplicates, 0 failed requests.
- Not counted: `fa500-1`, `fa500-2` (standby). Counted but disturbed (host 96 to 100%, other programs, no standby): `fa500-4`, `fa500-5`, `fb500-3`.
- The reason given for the shared pool's 1.7 s (up to 48 prefetched bulk emails) is marked as likely in the file; it was not traced.

**Scenario D built:**
- `load_tests/locustfile.py`: `--scenario d`, 3,000 bulk + 30 OTP.
- `load_tests/bench_stack.py`: `up --transient-rate`, `--retry-backoff-max`, `--stale-queued` (passed to the workers only when given); `locust --fault redis|worker --fault-after --fault-for` (a thread stops Redis, or kills `notifyx-worker-bulk-1`, and always starts it again). `down` drops those variables.
- `load_tests/measure.py`: per kind `retried_sent`, `publish_delay` (created to queued, first attempts only) and `publish_delay_late` (over 1 s).
- `load_tests/README.md`: scenario D section. phases.md 6.3: D annotated, not ticked.

**Tried once each, small load (1,200 bulk + 12 OTP, 20 users, 100 ms; not benchmarks):**
- 20% failing attempts (`dt-transient`): 0 failed requests; all 1,212 `SENT`; 247 retried, all of them sent; 0 dead letters, 0 duplicates.
- Redis stopped 22 s (`dt-redis`): 0 failed requests, but the slowest took 23.9 s; all `SENT`; 2 retried; 66 notifications published later than 1 s (bulk p95 22.8 s); 0 unpublished events, 0 dead letters, 0 duplicates.
- Bulk worker killed, back after 11 s (`dt-worker`): 0 failed requests; all `SENT`; 0 retried, 0 dead letters, 0 duplicates; bulk queue wait p95 15.4 s.

**Left as it is:** development stack back; `notifyx-postgres-1` stopped (about 210,000 notifications in its volume); raw JSON in `load_tests/results/`; the drivers and raw outputs of the runs are in the session's scratch folder, not in the repo.

**Open:** the recorded scenario D runs (3 per fault) and their section in benchmarks.md; NFR-P5 from them; the user commits (two commits proposed); `fa500-4`/`-5` could be repeated on a quiet machine.

### 2026-12-14: Formal runs with the 60% cap; `documentation/benchmarks.md` written

**Asked:** "Haan, cap ke saath" (the formal numbers are taken with the 60% CPU cap), then "write benchmarks.md when the runs finish".

**Changed:**
- `documentation/benchmarks.md` (new): setup, limits, commands, the 24 counted runs with medians, CPU and memory, the reading of A against B, the missed targets, what is not measured.
- `load_tests/bench_stack.py`: `up --shared-pool` (stops both dedicated pools, starts `worker-shared`); `up` without it and `down` remove `worker-shared`; `BENCH_WORKER_SHARED_CPUS` = bulk + OTP share. `docker-compose.bench.yml`: `cpus` on `worker-shared`.
- `127.0.0.1` instead of `localhost` for the benchmark database in `bench_stack.py`, `docker-compose.bench.yml` and `load_tests/README.md`: the port is published on IPv4 only, and with `localhost` the pure-Python psycopg on the host waited 130 s on IPv6 before connecting (measured: 0.1 s with `127.0.0.1`).
- phases.md 6.3: scenarios 0, A, B, C ticked with notes; "Measure" and "Record" stay open (scenario D).

**Ran:** 29 Locust runs through a temporary driver script in the session's scratch folder (not in the repo), each followed by `measure.py --json`. Counted: scenario 0 (`f0-4`, `f0-5`, `f0-6`), A (`fa-1` to `fa-3`), B (`fb-1` to `fb-3`), C at 10, 20, 30, 40, 50 users (`fc10-1` to `fc50-3`). Not counted: `f0-1` and `f0-2` (host at 96 to 100% from the assistant's own hung diagnostic commands) and `f0-3` (stopped, when the driver was restarted for the `localhost` fix). All numbers are in benchmarks.md. In short, medians: 0 failed requests of 91,151; every notification `SENT`, 0 retried, 0 dead letters, 0 duplicates; A 47.1 requests/s, OTP queue wait p95 42 ms; B 47.9 requests/s, OTP queue wait p95 40 ms; C from 9.9 requests/s (API p95 220 ms) to 48.7 (p95 1100 ms); scenario 0 OTP queue wait p95 245 ms.

**Reading:** NFR-P2 and P3 met, NFR-P1 and P4 missed, NFR-P5 not measured. A and B do not differ because no bulk backlog formed at 100 ms provider latency (median 9 to 27 waiting): the isolation effect is not shown by these runs. The cap holds the containers, not the host (host total up to 100% at the samples).

**Left as it is:** development stack back (`bench_stack.py down`); `notifyx-postgres-1` stopped, about 140,000 trial and benchmark notifications in its volume; raw JSON in `load_tests/results/` (git-ignored).

**Open:** A and B with a backlog (500 ms latency); scenario D; whether the formal runs get production-like settings (`DEBUG` off, JSON or WARNING logs); the 14 statements per request.

### 2026-12-14: Benchmark defaults (8 x 2, no keep-alive) and the 60% CPU launcher

**Asked:** "Haan, bana do": make 8 processes and keep-alive off the benchmark stack's default. Then, during the work: "if the computer has 12 cores, use 60% of the cores and leave the rest for other tasks; code the load testing that way".

**Changed:**
- `docker-compose.bench.yml`: the `api` command there is gunicorn with `--workers=${BENCH_API_WORKERS:-8} --threads=${BENCH_API_THREADS:-2} --keep-alive=0`; `cpus` limits on api, worker-otp, worker-bulk and postgres from `BENCH_*_CPUS` (0, no limit, unless set). Development (`docker-compose.yml`, `config/gunicorn.py`) is unchanged: 4 x 4, keep-alive 5 s, no limits.
- `load_tests/bench_stack.py` (new, standard library and the docker CLI only): `plan`, `up`, `locust -- <arguments>`, `down`. Budget = logical cores x 0.6 (`--share`), split api 42%, worker-bulk 25%, postgres 15%, worker-otp 8%, Locust 8%; gunicorn processes = whole CPUs of the API's limit (at least 2), 2 threads. On this machine: 7.2 CPUs; api 3.02 (3 x 2), worker-bulk 1.8, worker-otp 0.58, postgres 1.08, Locust 0.58. Redis, relay and beat are not limited (Redis is shared with development, a limit would recreate it on every switch).
- `load_tests/README.md`: the launcher section; the Smart App Control note now points to it.
- Images: `notifyx-locust:bench` built by the launcher; the assistant's `notifyx-locust:trial` removed.

**Ran (single runs, noted, not claimed):**
- Without limits, new defaults (`benchdef100`, 100 users): 5,756 requests, 0 failed, 93.9 requests/s, p50 110 ms, p95 950 ms, p99 1700 ms; api 344%, host CPU 93%. `measure.py`: all `SENT`, 0 retried, 0 dead letters, 0 duplicates, bulk sent 53.6/s.
- `bench_stack.py up`: containers recreated with `NanoCpus` 3.02, 1.8, 0.58 and 1.08; api command `--workers=3 --threads=2 --keep-alive=0`; database `postgres`, provider `fake`.
- With the 60% limits, 100 users: `cap60` 3,373 requests, 0 failed, 55.1 requests/s, p50 1200 ms, p95 3600 ms; `cap60b` 2,954 requests, 0 failed, 48.0 requests/s, p50 1700 ms, p95 3600 ms. `measure.py --run cap60b`: 3,022 notifications, all `SENT`, 0 dead letters, 0 duplicates; OTP queue wait p50 23 ms, p95 182 ms; bulk sent 43.8/s.
- CPU during `cap60b` (two samples): api 149 and 289%, worker-bulk 137 and 167%, postgres 112 and 99%, Redis 11 and 23%, Locust 18 and 31%: about 4.2 and 6.2 CPUs in the containers, under the 7.2 budget. The host's total read 77 and 90%, because it already stood at 22 to 31% before the run and Docker's virtual machine has overhead of its own.
- `bench_stack.py down`: containers back without limits, 4 x 4, host PostgreSQL, `.env` provider; `/api/schema/` 200. `ruff check .` and `ruff format --check .` clean.

**Reading:** under the limit the API has about 3 CPUs and serves about 50 requests/s, so 100 users overload it (median above 1 s). Under the limit, run scenario C with fewer users (about 40) or accept the lower ceiling. The limit holds the containers, not the whole machine.

**Open:** which numbers go into `benchmarks.md`, the limited ones or the unlimited ones (the user decides); whether `LOG_LEVEL=WARNING` is used for the formal runs; scenario D; the formal runs.

### 2026-12-14: The limit under load, measured on a quiet machine (no code changed)

**Asked:** "Haan, band hain": the other project's jobs were off; measure the load limit again.

**Setup:** benchmark stack (`docker-compose.bench.yml`), fake provider 100 ms, 8 bulk and 4 OTP processes, laptop with 6 cores / 12 logical, host CPU 22% before. Throwaway scripts and one-off `docker compose run` containers, all removed. Single runs, noted, not claimed.

**Locust, scenario c:**

| Run | gunicorn | Users | Failed | Requests/s | p50 / p95 / p99 | API CPU |
|---|---|---|---|---|---|---|
| `quiet10` | 4 x 4 | 10 | 0 | 9.9 | 100 / 160 / 230 ms | |
| `quiet100` | 4 x 4 | 100 | 0 | 83.2 | 810 / 1700 / 1900 ms | 400 to 415%, host 93 to 100% |
| `quiet100w8` | 8 x 2 | 100 | 0 | 74.3 | 320 / 2200 / 3600 ms | 360%, host 80% |
| `quiet100ka0` | 8 x 2, `--keep-alive 0` | 100 | 0 | 94.5 | 310 / 720 / 900 ms | 356%, host 82% |
| `quiet10w8` | 8 x 2 | 10 | 0 | 6.1 (as printed) | 100 / 200 / 240 ms | |

During `quiet100` every PostgreSQL client backend was idle or idle in transaction, waiting for the client (`ClientRead`): no lock or WAL waits.

**Plain HTTP client inside the api container (back-to-back requests on kept-alive connections):**

| Variant | 1 client | 16 clients |
|---|---|---|
| 4 x 4, workers running | 28 ms | 77 requests/s (4 clients: 84) |
| 4 x 4, workers stopped | 20 ms | 123 requests/s |
| 4 x 4, `DEBUG=False` | 40 ms | 80 requests/s |
| 4 x 4, `DEBUG=False`, `LOG_LEVEL=WARNING` | 31 ms | 103 requests/s |
| 8 x 2 | 28 ms | 127 requests/s |
| 8 x 2, `DEBUG=False`, `LOG_LEVEL=WARNING` | 25 ms | 148 requests/s |

**Findings:**
1. **The API is CPU-bound, not database-bound.** On 4 processes it stops near 80 requests/s with the container at 400% CPU: about 40 to 48 ms of CPU per request under load (25 ms alone). More threads add nothing (4 clients already reach the ceiling); more processes do (127 with 8).
2. **The workers share the same cores.** Stopping them raised the 4 x 4 ceiling from 77 to 123 requests/s.
3. **Logging costs CPU.** INFO logs off (`LOG_LEVEL=WARNING`) gave 103 instead of 80 on 4 x 4. `DEBUG=False` alone changed nothing measurable.
4. **Keep-alive connections spread unevenly.** With Locust's 100 kept-alive connections, 8 x 2 was no better than 4 x 4 and the API used only 360% of 800%; with `--keep-alive 0` the same run reached 94.5 requests/s (100 asked) and p95 fell from 2200 to 720 ms. Reading: a connection stays with the process that accepted it. Supported by that one run, not proven further.
5. Likely, not tested: the 100 ms median at only 10 users comes from Locust's users starting together and then sending in the same instant each second.

**Not changed:** `config/gunicorn.py` and the compose defaults (4 x 4, keep-alive 5 s). Proposed for the formal runs, each for the user to decide: `API_WORKERS=8`, `API_THREADS=2`; keep-alive 0 on gunicorn, or a reverse proxy in front as in production; `LOG_LEVEL=WARNING` or JSON logs; fewer round trips and less work in the fast path as a later optimisation.

**Left as it is:** app containers back on the host's PostgreSQL, `.env` provider, default rate limits and 4 x 4; `notifyx-postgres-1` stopped (data kept, about 45,000 trial notifications).

### 2026-12-14: Benchmarks moved to the compose PostgreSQL (`docker-compose.bench.yml`); trials

**Asked:** "Haan, le jao": run PostgreSQL as the compose `postgres` container for the benchmarks.

**Changed:**
- `docker-compose.bench.yml` (new): an override. The app containers get `POSTGRES_HOST=postgres`, port 5432 and wait for a healthy `postgres`; the service is published on `127.0.0.1:5433` instead of 5432 (`!override`), so the native PostgreSQL keeps running. Selected with `COMPOSE_FILE="docker-compose.yml;docker-compose.bench.yml"`. Without it nothing changes: development stays on the host's PostgreSQL.
- `docker-compose.yml`: one-off service `migrate` (profile `migrate`, `docker compose run --rm migrate`), as task 6.1 plans.
- `load_tests/README.md` (benchmark database, `-r` with `--tier 0`), phases.md 6.1 annotation.

**Ran (real results; single runs on a noisy laptop, noted, not claimed):**
- `docker compose up -d postgres` and `run --rm migrate` on the existing volume `notifyx_postgres_data`: the three missing migrations applied. `setup_load_test.py` against it (host shell with `POSTGRES_HOST=localhost`, `POSTGRES_PORT=5433`): client and key created. `load_tests/.api_key` now holds the benchmark database's key; the development client `load-test` got no new key.
- Round trip from the api container: `SELECT 1` 0.26 ms (3.12 ms to the host).
- One request alone, in-process (Django test client, median of 40): **36.7 ms wall, 16 ms in SQL, 25 ms CPU**; on the host's PostgreSQL it was 112 ms and 60 ms. Still 14 statements.
- Locust, scenario c, fake provider 100 ms, through HTTP:

| Run | gunicorn | Users | Requests | Failed | Requests/s | p50 / p95 / p99 |
|---|---|---|---|---|---|---|
| `benchc10b` | 4 x 4 | 10 | 352 | 0 | 9.8 | 210 / 400 / 430 ms |
| `benchc100c` | 4 x 4 | 100 | 4,537 | 0 | 75.3 | 890 / 1900 / 2600 ms |
| `benchc10w8` | 8 x 2 | 10 | 357 | 0 | 9.9 | 110 / 260 / 330 ms |
| `benchc100w8` | 8 x 2 | 100 | 4,745 | 0 | 78.6 | 730 / 2000 / 3200 ms |

- `measure.py --run benchc100w8`: 4,806 notifications, all `SENT`, 0 retried, 0 dead letters, 0 duplicates. OTP queue wait p50 25 ms, p95 51 ms; bulk queue wait p50 16.4 s; bulk sent 53.6/s; backlog median 831 when an OTP was queued.
- CPU during the 100-user runs (`docker stats`, one sample): api about 305 to 317% with 4 and with 8 processes, worker-bulk 150%, postgres 92 to 97%, Locust 26 to 28%. Another project's containers (autoclip jobs, not started or stopped by the assistant) used 130 to 410% during the runs.
- Invalid and not counted: `benchc10`, `benchc100`, `benchc100b` were started without `-r`, so Locust added one user per second (30 requests/s). The assistant's mistake.
- `ruff check .`, `ruff format --check .`, `docker compose config -q` for both file sets: clean.

**Reading:** the database move did what the profile predicted for a single request (3 times faster). It did not raise the throughput under 100 users or the HTTP latency at 10 users, and doubling the gunicorn processes changed nothing. So under load the limit is somewhere else and is **not yet found**: candidates are the whole machine's CPU (12 logical cores shared by the API, 12 Celery processes, PostgreSQL, Locust, Windows and the other project's jobs) and PostgreSQL near one full core. The earlier estimate "45 to 50 ms less per request" holds only for a request alone.

**Left as it is:** app containers back on the host's PostgreSQL, `.env` provider and default rate limits; `notifyx-postgres-1` stopped (data kept); about 15,000 trial notifications in the benchmark database.

**Open:** find the limit under load on a quiet machine (no other project's jobs), then decide on fewer round trips in the fast path; scenario D, formal runs, `documentation/benchmarks.md`.

### 2026-12-14: Where the API's 130 ms per request go (investigation, no code changed)

**Asked:** "Haan, dhoondo": find why one `POST /notifications/` takes about 130 ms without load.

**How:** throwaway scripts piped into `manage.py shell` in the `api` container (Django test client, the `load-test` key passed as an environment variable, never printed; cProfile; `connection.queries`). Scripts deleted afterwards. About 130 more notifications of client `load-test` were created; the workers (on the `.env` provider) sent them to Mailpit.

**Measured (single runs, noted, not claimed):**
- One request in the container: 111.7 ms wall, **14 SQL statements, 60 ms in SQL**. Profile of 30 requests: 138 ms each, `psycopg ... wait` 1.9 s of 4.2 s, 480 waits (16 per request).
- The 14 statements: API key lookup; `last_used_at` UPDATE; template SELECT; `BEGIN`, notification INSERT, outbox INSERT, `COMMIT`; then the outbox fast path after the commit (`outbox.dispatch`, 52 ms per request): `BEGIN`, event SELECT, reservation UPDATE, `COMMIT`, notification to `QUEUED`, event `published_at`; a last notification status SELECT.
- One round trip, median of 100: container to the host's PostgreSQL (`host.docker.internal`) `SELECT 1` **3.12 ms**, autocommit UPDATE 3.8 to 4.8 ms; natively on the host `SELECT 1` **0.68 ms**, UPDATE 2.19 ms; container to a throwaway `postgres:17` container on the compose network `SELECT 1` **0.22 ms**, UPDATE 0.94 ms (probe container removed). Container to the compose Redis: ping 0.73 ms.
- `synchronous_commit` off changed a write by under 1 ms: the WAL flush is not the main cost. Host PostgreSQL: 18.4, `fsync` on, `max_connections` 100. The container uses psycopg's binary implementation, the host the pure-Python one (Smart App Control).

**Cause:** about half of a request is waiting for PostgreSQL, and that is the number of round trips (14 statements) times a slow hop: Docker Desktop's path from a container to a service on the Windows host costs about 3 ms per round trip, against 0.2 ms inside the Docker network. The rest, about 50 ms, is Python (DRF, ORM, development settings with `DEBUG`) and the Redis publish.

**Correction:** the 0.85 ms "PostgreSQL round trip from the container" noted in the trial entry below was not reproduced; two later measurements gave 3.1 ms. The trial's reading "not the network" was wrong.

**Options, none started (each needs the user's go-ahead):**
1. Run PostgreSQL as the compose `postgres` service for the benchmarks (already planned in task 6.1). Estimated from the numbers above, not measured: roughly 45 to 50 ms less per request. The compose database has its own data and its port clashes with the native service on 5432.
2. Fewer round trips in the fast path (for example the event SELECT plus UPDATE as one `UPDATE ... RETURNING`). Changes `outbox.py`, core architecture: ask first.
3. Benchmark with `DEBUG=False`.
4. More gunicorn threads: raises throughput, not the per-request time; mind `max_connections`.

### 2026-12-14: Scenario C trial on the gunicorn API (noted, not claimed)

**Asked:** "Haan, trial chalao": a small scenario C trial on the new `api` container.

**Found first:**
- Locust was not installed in this machine's `.venv`; `pip install -r requirements/development.txt` installed the existing pins.
- Smart App Control blocks gevent's DLL here ("An Application Control policy has blocked this file"), so Locust can't run natively. The control was left alone. Locust ran in a throwaway image `notifyx-locust:trial` (`notifyx-app:dev` plus `development.txt`), in the api container's network namespace (`--network container:notifyx-api-1`), so the locustfile's local-host check still holds with `--host http://localhost:8000`.

**Setup:** workers, relay and beat recreated on the new image with the fake provider at 100 ms; api with `THROTTLE_RATE_NOTIFICATIONS` and `THROTTLE_RATE_OTP_SEND` at 6000000/min; 4 gunicorn workers x 4 threads; 8 bulk and 4 OTP processes; host PostgreSQL; a 12-core laptop that also ran Locust and other containers. `setup_load_test.py` created the client `load-test` and wrote `load_tests/.api_key`.

**Runs (one each, trial only):**

| Run | Users | Requests | Failed | Requests/s | API p50 / p95 / p99 |
|---|---|---|---|---|---|
| `trialc100` | 100 for about 60 s | 5,037 | 0 | 82.1 | 1100 / 1500 / 1800 ms |
| `trialc10` | 10 for about 35 s | 354 | 0 | 9.8 | 130 / 180 / 200 ms |

`measure.py --run trialc100`: 5,116 notifications, all `SENT`, 0 retried, 0 dead letters, 0 duplicates, 0 unpublished outbox events. OTP (50): queue wait p50 28 ms, p95 75 ms, p99 503 ms; delivery p50 223 ms, p95 354 ms. Bulk (5,066): queue wait p50 21.1 s, p95 33.9 s; accepted 82.5/s, sent 52.5/s. Bulk backlog when an OTP was queued: median 1,099, max 2,160. The database has 78 more notifications than Locust counted (plus the probe): requests still in flight when Locust stopped were accepted by the API.

**Reading:**
- gunicorn held 100 users with no failed request; `runserver` failed 67% at 500 users and was above 1 s around 30 to 40 requests/s.
- The API is saturated near 82 requests/s with 16 threads: the users asked for 100/s and the median was 1.1 s. Without load a request still takes about 130 ms. Not the network: one PostgreSQL round trip from the container took 0.85 ms and one Redis round trip 0.28 ms. Where the 130 ms goes is not yet known; find it before the formal scenario C runs.
- `measure.py` was not run for `trialc10`.

**Changed:** `load_tests/README.md` (how to run Locust in a container under Smart App Control). No code changed.

**Left as it is:** all five app containers are back on the `.env` provider and the default rate limits (recreated without the variables); the `api` container runs on port 8001; image `notifyx-locust:trial` is kept for the next runs; about 5,470 trial notifications of client `load-test` are in the development database.

**Open:** the 130 ms per request; whether Locust in Docker becomes a compose service; scenario D, the formal runs and `documentation/benchmarks.md`.

### 2026-12-14: gunicorn image built (task 6.1, first checkbox); `api` compose service

**Asked:** what is left in Phase 6.3 (answered from the docs and `load_tests/`); then "create the gunicorn Docker image on this system", the blocker for the tiers and scenario C.

**Changed:**
- `requirements/production.txt`: `gunicorn==27.0.1` (the user asked for the gunicorn image; its only dependency, `packaging`, was already pinned).
- `Dockerfile`: two stages (packages into `/opt/venv` in the first, copied into the second), non-root, default command gunicorn. One image, `notifyx-app:dev`, for the API and the workers.
- `config/gunicorn.py` (new): gthread, 4 workers x 4 threads by default, `child_exit` hook for prometheus_client's multiprocess mode.
- `docker-compose.yml`: service `api` (gunicorn, `API_WORKERS`, `API_THREADS`, host port `127.0.0.1:${API_PORT:-8001}`, host PostgreSQL, no migrations, `METRICS_PORT` 0, `THROTTLE_RATE_NOTIFICATIONS` and `THROTTLE_RATE_OTP_SEND` overridable from the shell); the worker environment got the anchor `worker-environment`.
- `.env.example`: `API_WORKERS`, `API_THREADS`, `API_PORT`.
- Docs: phases.md 6.1 (first checkbox ticked, second annotated), architecture.md §12.1 tree (Dockerfile line, `config/gunicorn.py`), `load_tests/README.md` (how to run the API in Docker for the tiers).

**Ran (real results):**
- `docker compose build api`: built `notifyx-app:dev`, 405 MB, Python 3.14.11, gunicorn 27.0.1, user `notifyx`.
- `docker compose up -d api`: `notifyx-api-1` up on 127.0.0.1:8001, 4 gthread workers booted, about 326 MiB.
- `curl`: `/api/schema/` 200, `/metrics` 200 (100 `notifyx_` lines), `/api/v1/notifications/` without a key 401 with the JSON envelope, with a wrong key 401, unknown path 404.
- In the container: 8 API clients read from the host's PostgreSQL; `migrate --check` exit 0.
- `ruff check .` and `ruff format --check .`: clean. `docker compose config -q`: exit 0.
- No test files were created. No load was sent.

**Open:**
- The `api` container is left running on port 8001; `runserver 8001` can't start while it runs (`docker compose stop api`).
- The four background containers still run the image they were created from; `docker compose up -d worker-otp worker-bulk outbox-relay beat` recreates them on the new one (same code, same packages plus gunicorn).
- Development settings on gunicorn serve no static files, so the admin has no CSS there. No healthcheck yet (task 6.2). The rest of 6.1's compose task (postgres in the stack, `migrate` service, profiles) is open.
- 6.3 as before: scenario D, the formal runs, `documentation/benchmarks.md`.

### 2026-12-11: Phase 5 marked done; API key and Grafana Q&A

**Asked:** how to generate the API key; why `create_api_client` exists; a lost key; the `APIClient` model line by line; what is left in Phases 5 and 6; how to open the Grafana dashboard; then "dashboard theek hai, Phase 5 done mark kar do"; then how the Phase 3 OTP service works (explanation with a diagram, from `apps/otp/services.py` and `store.py`).

**Scan:** no manual changes at any of the requests (only `.ruff_cache/`). The repository snapshot said the Prometheus API target was port 8000; the file says 8001 (corrected in §2).

**Modified:** [phases.md](phases.md) (progress table: Phase 5 ✅ Done; acceptance 4 evidence ✅ with the user's look at the dashboard), this file. No code changed.

**Commands and real results:** `ruff check .` and `ruff format --check .` clean (147 files); `makemigrations --check --dry-run`: no changes. Read-only checks: `docker ps` (the NotifyX containers run), Prometheus targets API (all 5 `up`), `/metrics` on port 8001 answered 200. No tests run (no code changed). No git commands.

**Notes:** the dev database has a client `demo-shop` (the user's `create_api_client demo-shop` answered "already exists"). Grafana takes `GRAFANA_ADMIN_PASSWORD` only when its database is first created; the user logged in with the default password and set a new one in the UI. There is no command for key rotation, only the admin action.

**Open:** items 69 to 71 and 73; the user's commit of Phases 3, 4 and 5; the go-ahead for Phase 6.

### 2026-12-10: SMTP login bug fixed (item 74); Gmail sending works

**Asked:** "Haan, fix karo".

**Scan:** no manual changes (about 18:25 IST).

**Modified:** [apps/providers/smtp.py](../apps/providers/smtp.py) (`login()` with one mechanism, `_new_connection()`, `_open()`, `check_login()`), [tests/unit/test_smtp_provider.py](../tests/unit/test_smtp_provider.py) (the login assertions, and 4 new tests in this kept file: fallback to `LOGIN`, no offered mechanism, the 535-then-disconnect regression, `check_login`).

**Commands and real results:** `ruff check .`, `ruff format --check .` clean; `makemigrations --check` no changes; `python -m pytest`: 612 passed. The four background containers rebuilt on the `.env` provider. Inside `worker-bulk`, against Gmail, nothing sent: `check_login()` with the real settings: OK (the user had corrected the App Password in `.env` meanwhile); with a deliberately wrong password set in memory only: `PermanentProviderError smtp_auth_failed`. The notification that had been retrying (`4b4073d9`) ended `SENT` on its 6th attempt, a real email to the user's own address. No git commands.

**Open:** nothing from this fix. The four new tests live in a kept test file (rules golden rule 8 says test files are temporary): the user may want them removed.

### 2026-12-10: Q&A, Gmail refuses the stored SMTP credentials (shown as smtp_connection_error)

**Asked:** whether `smtp_auth_failed` means `WORKER_SMTP_PASSWORD` is wrong; and why, after adding `WORKER_SMTP_USE_TLS=True`, a notification stayed `QUEUED` with `smtp_connection_error`.

**Scan:** no manual changes (about 18:10 IST).

**Finding (no files changed except this one):** inside `worker-bulk`, TLS is now on, and connect, EHLO and STARTTLS to `smtp.gmail.com:587` work (certificate verified). The login fails: with a single AUTH mechanism Gmail's answer is `535 5.7.8 Username and Password not accepted (BadCredentials)`, for the stored password and for the same password without its three spaces. The stored values have the shape of a Gmail address and a 16-character App Password, so the pair itself is not accepted (a revoked App Password, or one made in another Google account than `WORKER_SMTP_USER`). NotifyX showed it as `smtp_connection_error` because of the bug in §4 item 74. Only non-secret facts were read (lengths, character classes, the server's reply); three login attempts were made with the stored settings; no email was sent.

**Open:** the user makes a new App Password and puts it into `.env`; item 74.

### 2026-12-10: Q&A, first real Gmail send failed with smtp_not_supported

**Asked:** why two notifications created through Swagger ended `FAILED` with `smtp_not_supported` although the template was created.

**Scan:** no manual changes (about 18:00 IST).

**Finding (no files changed except this one):** the worker containers had `SMTP_HOST=smtp.gmail.com`, `SMTP_PORT=587`, a user and a password, but `SMTP_USE_TLS=False`: `WORKER_SMTP_USE_TLS` is not `True` in the user's `.env` (compose defaults it to `False`). Without STARTTLS Gmail does not offer login, so smtplib raises `SMTPNotSupportedError`, which `SMTPProvider` maps to the permanent error `smtp_not_supported` (1 attempt, no retry, no dead letter: as designed). Fix for the user: `WORKER_SMTP_USE_TLS=True` in `.env`, then `docker compose up -d worker-otp worker-bulk outbox-relay beat`. The stored password is 19 characters long, which looks like an App Password typed with its three spaces; to remove them if Gmail then answers `smtp_auth_failed`. Read from the container: only non-secret values and the password's length.

### 2026-12-10: Monitoring containers started; dashboard queries checked

**Asked:** "Haan, start karo" (the three monitoring containers).

**Scan:** no manual changes (about 17:05 IST).

**Modified:** [docker-compose.yml](../docker-compose.yml) (Grafana on `GRAFANA_PORT`, default 3030), [.env.example](../.env.example) (`GRAFANA_PORT`), [docker/prometheus/prometheus.yml](../docker/prometheus/prometheus.yml) (API target port 8001), `config/settings/development.py` (`host.docker.internal` allowed), [apps/core/metrics.py](../apps/core/metrics.py) (`notifyx_queue_length`, `initialize()`), `apps/notifications/apps.py`, `apps/notifications/outbox.py` (`measure_queues()`), `run_outbox_relay.py`, the dashboard JSON (queue-length panel), `load_tests/README.md`, phases.md, architecture.md §13 and §14.

**Created and deleted:** the temporary test file `tests/api/test_tmp_phase5b.py` (3 tests, passed, deleted).

**Commands and real results:**
- `docker compose --profile monitoring up -d`: the three images pulled; Prometheus and celery-exporter started; Grafana failed first (`127.0.0.1:3000` already allocated by another project's container), then started on 3030.
- Prometheus targets: the four container targets `up`; the API target first `down` (`400`: the host's port 8000 belongs to another Django project), then `up` against a temporary NotifyX `runserver 8001` that the assistant started and stopped again.
- First smoke run: 10 of 12 panel queries had data; the OTP queue-wait series and the queue lengths were missing (item 73 c and d). After the fix: 611 tests passed with the temporary file, the containers were rebuilt, and in the second smoke run all 12 panel queries returned data (numbers in phases.md).
- Final: 608 tests passed; `ruff check .`, `ruff format --check .` clean; `makemigrations --check` no changes; `docker compose config --quiet` valid. Every notification of the runs ended `SENT` (1,621 in the last 30 minutes) before the four background containers were put back on the `.env` provider (`smtp`). No git commands. No real email was sent by the assistant.

**Not done / open:** the assistant did not log in to Grafana, so the rendered dashboard has not been seen; Phase 5 stays 🟨 until the user has looked. Items 69 to 71 and 73.

### 2026-12-10: Phase 5 built (analytics, structured logging, metrics); monitoring containers not started

**Asked:** "Haan, start karo" (items 64 to 68). During the work the user asked why three Docker images and what Grafana is for; that was answered in the chat, and the images were kept out of the default stack.

**Scan:** no manual changes (about 16:50 IST).

**Created:** [apps/core/metrics.py](../apps/core/metrics.py), `apps/analytics/` (startapp: `services.py`, `serializers.py`, `views.py`, `urls.py`, `apps.py`, placeholders), [docker/prometheus/prometheus.yml](../docker/prometheus/prometheus.yml), `docker/grafana/provisioning/` (datasource, dashboard provider, `notifyx-overview.json`).

**Modified:** [apps/core/logging.py](../apps/core/logging.py) (rewritten), `apps/core/apps.py`, `apps/core/middleware.py`, `apps/clients/authentication.py`, `apps/notifications/` (services, outbox, serializers, views, `run_outbox_relay`), `apps/otp/services.py` (`verify_otp` counts the result, logic moved unchanged into `_check_otp`), `config/__init__.py`, `config/celery.py`, `config/urls.py`, `config/settings/` (base, production, test), `docker-compose.yml`, `.env.example`, `requirements/base.txt`, `load_tests/README.md`, two kept tests (`tests/api/test_notification_api.py`, `tests/api/test_api_docs.py`), and the docs: phases.md (Phase 5), architecture.md (§10, §12.1, §13, §14), rules.md (§8).

**Deleted:** the temporary test file `tests/api/test_tmp_phase5.py`; `apps/analytics/tests.py` (startapp's stub).

**Commands and real results:**
- `pip install structlog==26.1.0 prometheus_client==0.26.0 django-prometheus==2.5.0`: installed; `pip check` clean.
- The first `manage.py startapp` failed: `LOGGING` still named the removed `KeyValueFormatter`. Fixed by updating the settings first, then startapp ran.
- Kept suite after the changes, run with `-x`: it stopped at the first failure (the detail's new `attempts` field) after 55 passed; 608 passed after the two test updates. With the temporary file: 635 passed, 1 failed (the test expected 4 queries, the summary makes 5; test and docstring corrected), then 636 passed (28 temporary). After deleting it: 608 passed.
- `ruff check .`, `ruff format --check .`: clean. `makemigrations --check`: no changes (Phase 5 has no migration). `manage.py check`: no issues. `docker compose config --quiet`: valid; the monitoring services appear only with `--profile monitoring`.
- Docker: the four background containers rebuilt on the fake provider; 60-email smoke run OK (60 `SENT`, 0 duplicates). Inside the containers: `worker-bulk:9100/metrics` showed 60 sends summed over 8 processes; `outbox-relay:9100/metrics` showed the two outbox gauges; worker log lines carried the task context. Then the four containers were started again on the `.env` provider (`smtp`).
- No git commands. No real email was sent by the assistant.

**Not done / open:** the monitoring containers (not pulled, not started) and with them acceptance 4; `LOG_FORMAT=json` was checked in tests only, the stack ran with `console`; items 69 to 71.

### 2026-12-10: Phase 5 scope chosen (without SES); ask-first items listed

**Asked:** "Haan, baaki 3" (build Phase 5 without the SES tasks).

**Scan:** no manual changes.

**Done (no files changed except this one):** package versions and their Python 3.14 and Django 6.0 support checked (pip dry run, PyPI metadata); image tags looked up on Docker Hub; items 64 to 68 written. Nothing installed, no code changed. Phase 5 has not started.

### 2026-12-10: Phase 4 marked done; Phase 5 explained

**Asked:** "Phase 4 done maan lo, ab Phase 5 samjhao".

**Scan:** only `.ruff_cache` files were newer than this file; no manual changes.

**Changed:** [phases.md](phases.md) progress table: Phase 4 ✅ Done (4.5 deferred). No code changed.

**Answer:** Phase 5 explained task by task (5.1 webhooks, 5.2 delivery tracking, 5.3 analytics, 5.4 structlog, 5.5 metrics and Grafana). Pointed out that 5.1, 5.2 and acceptance criteria 1 to 3 need SES and SNS, which Gmail SMTP does not have; options given (skip them, or bring SES back later). Phase 5 has not started.

### 2026-12-10: SES provider removed at the user's request

**Asked:** an explanation of the Phase 4 tasks with examples and of why SES was built although Gmail was chosen; then "SES ka code hata do", and a commit message.

**Scan:** no manual changes (both requests).

**Deleted:** `apps/providers/ses.py`.

**Modified:** [registry.py](../apps/providers/registry.py), `apps/providers/apps.py` and `apps/notifications/models.py` (comments), [base.py](../config/settings/base.py), `config/settings/test.py`, [.env.example](../.env.example), [requirements/base.txt](../requirements/base.txt), `tests/unit/test_provider_registry.py`, [phases.md](phases.md) (4.5 unticked, deferred note), [architecture.md](architecture.md) §13 (two rows).

**Commands and real results:** `pip uninstall` of the five packages: done, `pip check` clean. `ruff check .` and `ruff format --check .`: clean. `makemigrations --check`: no changes. `python -m pytest`: 608 passed. `docker compose up -d --build` of the four background services: all up, provider `smtp`, boto3 not in the image. No git commands; a commit message was given to the user in the chat.

**Open:** item 63.

### 2026-12-10: Phase 4 implementation choices confirmed (items 58 to 61)

**Asked:** "Haan, confirm".

**Scan:** no manual changes.

**Changed:** [architecture.md](architecture.md) §15: decision rows D20 to D23. No code changed, so no lint or test run.

**Open:** the manual SES send (Phase 4 stays 🟨); the user's commits for Phases 3 and 4; a go-ahead for Phase 5.

### 2026-12-10: Phase 4 built (reliability and fault tolerance); acceptance 1 to 7 passed

**Asked:** "Ab phase 4 ke baaki proposals approve karke start karo" (after the user put the Gmail SMTP values into `.env` and restarted the workers).

**Scan:** no manual changes (about 12:10 IST). The dev database had no notification in a non-final status before the runs.

**Created:** [apps/notifications/outbox.py](../apps/notifications/outbox.py), [migration 0003](../apps/notifications/migrations/0003_add_reliability_models.py), [run_outbox_relay.py](../apps/notifications/management/commands/run_outbox_relay.py), [replay_dead_letters.py](../apps/notifications/management/commands/replay_dead_letters.py) (plus the two `__init__.py`), [apps/providers/ses.py](../apps/providers/ses.py), [load_tests/reliability_check.py](../load_tests/reliability_check.py).

**Modified:** `apps/notifications/` (models, enums, services, tasks, retry, routing, apps, admin, views, serializers), `apps/otp/services.py` (returns the `Delivery`; docstrings), `apps/providers/` (fake, registry, base and apps docstrings), `apps/core/exceptions.py` (`IdempotencyConflict`), `config/settings/base.py` and `test.py`, `docker-compose.yml`, `.env.example`, `requirements/base.txt`, `load_tests/README.md`, four kept tests (`tests/unit/test_deliver.py`, `test_provider_registry.py`, `test_fake_provider.py` docstring, `tests/api/test_api_docs.py`), and the docs: phases.md (Phase 4 ticks and evidence, Phase 2 known gaps closed), architecture.md (§5.1, §5.3, §7, §8, §9, §12.1, §13, D13 wording), rules.md (§7.4 wording).

**Deleted:** the temporary test file `tests/reliability/test_tmp_phase4.py` (rules golden rule 8).

**Commands and real results:**
- `pip install boto3==1.44.22 ...`: installed; imports fine under Smart App Control.
- `makemigrations notifications --name add_reliability_models`, `migrate` on the dev database: OK.
- Kept suite before the test updates: 604 passed, 4 failed (the expected behaviour changes). After: 608 passed. With the temporary file: 677 passed (69 temporary, all green on the first run). After deleting it: 608 passed.
- `ruff check .`, `ruff format --check .`: clean (after fixing DJ001, E501, I001, B905 findings). `makemigrations --check`: no changes. `manage.py check`: no issues. `docker compose config --quiet`: valid.
- Docker stack rebuilt (`worker-otp`, `worker-bulk`, `outbox-relay`, `beat`) on the fake provider for the runs; each run's numbers are in phases.md. Run 1 first looked like a failure: after 10 minutes 999 of 1,000 were `SENT` and 1 was `QUEUED` with 0 attempts. Its task was published at 12:32:23, as Redis was stopping, and never reached a worker; the recovery task republished it at 12:47:33 and it was sent (item 59).
- Afterwards the four containers were started again without overrides: provider `smtp`, host `smtp.gmail.com` (the user's `.env`). No real email was sent by the assistant. No git commands.

**Not done / open:** the manual SES send (no AWS touched). No real Gmail send was tested by the assistant. Items 58 to 61 need the user's confirmation. Phase 4's status is 🟨 until the SES checkbox is ticked or the user moves it.

### 2026-12-10: Worker SMTP account made overridable (Gmail now, SES later)

**Asked:** "mei email send karne ke liye gmail ka smtp password use karunga chalega na ?", then "Abhi Gmail, SES baad mei".

**Scan:** no manual changes (both requests).

**Changed:**
- [docker-compose.yml](../docker-compose.yml): the workers' five SMTP values read `WORKER_SMTP_*` with Mailpit defaults instead of fixed Mailpit values.
- [.env.example](../.env.example): `WORKER_SMTP_HOST`, `WORKER_SMTP_PORT`, `WORKER_SMTP_USE_TLS`, `WORKER_SMTP_USER`, `WORKER_SMTP_PASSWORD` (empty), with the Gmail values in a comment.
- [architecture.md](architecture.md) §13: one row for the five settings.

**Commands run, real results:** `docker compose config --quiet` with the real `.env`: valid. `docker compose config` with a throwaway env file (dummy POSTGRES values; the first try with an empty file failed on the required POSTGRES variables): defaults resolve to `mailpit`, `"1025"`, `"False"`, empty user and password; with `WORKER_SMTP_HOST=smtp.gmail.com`, `587`, `True` and a user set they resolve to those. No password was printed. No git commands.

**Not done / open:** no real Gmail send was made (the user has to add the App Password to `.env` and run `docker compose up -d worker-otp worker-bulk`). No Python code changed, so ruff was not run. Phase 4 items 49 to 56 still wait for the user.

### 2026-12-10: Q&A, Phase 4 ask-first items listed

**Asked:** "aage ab konsa phase hai and kya karneka hai woh mujhe samjao", then "Haan, list karo" (the Phase 4 ask-first items).

**Scan:** no manual changes (11:51 and 11:55 IST).

**Answer (no files changed except this one):** Phase 4 summarized, then the ask-first list written as §4 items 49 to 56 (boto3, AWS, migrations, `Idempotency-Key` contract, retry policy and claim, OTP delivery path, fake provider Redis db, order). Phase 4 has not started; no answer yet.

**Commands run:** `find`, `date`, `python -m pip install --dry-run boto3` (installed nothing). No git commands.

### 2026-12-09: Q&A, Phase 4 explained in simple words

**Asked:** "ab aage ka phase ko mujhe simple and easy language mei samjao with example".

**Scan:** no manual changes (17:36 IST).

**Answer (no files changed except this one):** explained Phase 4 (reliability) task by task in Hinglish with everyday examples: 4.1 outbox, 4.2 lease, attempt rows and `Idempotency-Key`, 4.3 retries with backoff and jitter (OTP 3 retries, 10 s cap; standard 5 retries, 600 s cap), 4.4 dead letters and replay, 4.5 Amazon SES, 4.6 stale-lease recovery, outbox pruning and fault injection, plus the 7 acceptance tests. Sources: phases.md Phase 4, architecture.md §5.3, rules.md §7.3. Phase 4 has not started; it waits for the user's go-ahead.

**Commands run:** `date`, `find`, `grep`, `awk`. No git commands.

### 2026-12-09: Q&A, where the commit checks (trailing whitespace etc.) come from

**Asked:** "jab koi commit kare tab trailing space and woh sab kaha se check ho raha hai".

**Scan:** no manual changes (16:36 IST); only `.ruff_cache` files were newer than this file.

**Answer (no files changed except this one):** `git commit` runs `.git/hooks/pre-commit` (written by `python -m pre_commit install`), which starts `.venv\Scripts\python.exe -m pre_commit` with `.pre-commit-config.yaml`. That config lists 9 hooks: 7 from pre-commit-hooks v6.0.0 (trailing whitespace, end of file, yaml, toml, merge conflict, large files, private key) and 2 from ruff-pre-commit v0.17.6 (ruff check `--fix`, ruff format). Ruff settings come from `pyproject.toml`. The hook code is cached in `%USERPROFILE%\.cache\pre-commit\repo*`. No CI, `.editorconfig` or `.vscode` settings exist, so these hooks are the only commit-time checks.

**Commands run:** `find`, `ls`, `cat`, `grep`, `date`. No git commands.

### 2026-12-09: Phase 3 choices confirmed (items 45 to 47); Phase 3 done

**Asked:** "45. haan, 46. haan, 47. abhi nahi, taaki purana output same rahe".

**Scan:** no manual changes (16:21 IST).

**Modified (docs only, no code):** [architecture.md](architecture.md) (§8 db 1 row: rate-limit counters; §12.1 `apps/otp` block matches the real files: `conf.py` added, `ratelimit.py` dropped because the issue script checks the limits; §13 `OTP_HASH_SECRET` and `OTP_ENCRYPTION_KEY` rows: required in production, derived in development; §15 new decisions D17, D18, D19), [rules.md](rules.md) (§3.1: the "Cache / throttling" row split into "Cache" and "API rate limits"), [phases.md](phases.md) (Phase 3 ✅ Done; the three "to confirm" notes now point to D17 to D19). "Last updated" set to 2026-12-09 in all three.

**Definition of done for Phase 3:** every task ticked, all six acceptance criteria demonstrated (previous entry), `ruff check .` and `ruff format --check .` clean (132 files), `makemigrations --check` no changes, new settings in `.env.example` and architecture §13, deviations agreed and written back (this entry), no secrets committed or logged, status updated. `python -m pytest`: 608 passed. Line endings (CRLF) and the em-dash count of the edited docs checked: no em-dash added.

**Open:** the user commits Phase 3; Phase 4 go-ahead; items 41, 39, 29 unchanged.

### 2026-12-09: Phase 3, secure OTP service

**Asked:** "Go" for Phase 3 with the four ask-first items approved (1 `cryptography`, 2 the OTP design, 3 the `apps/otp` app made with Django's command, 4 the Redis retry setting). No other API may break; check the code before and after; professional, optimized code; explain the result line by line with a diagram.

**Scan:** no manual changes (start of the request, 15:03 IST). Before any change, the whole tree (145 files, without `.git`, `.venv`, `.env`, caches) was copied to the scratchpad as the "before" state, and the baseline was recorded: 608 tests passed, ruff clean, no missing migrations, OpenAPI schema saved (510 lines).

**Created:** [apps/otp/](../apps/otp/) (`manage.py startapp otp apps/otp`; the generated `tests.py` was deleted; `apps.py`, `conf.py`, `store.py`, `services.py`, `serializers.py`, `views.py`, `urls.py`, placeholder `models.py` and `admin.py`), [apps/core/crypto.py](../apps/core/crypto.py), [apps/core/redis.py](../apps/core/redis.py), [apps/clients/throttles.py](../apps/clients/throttles.py), migrations [email_templates 0002](../apps/email_templates/migrations/0002_seed_otp_default_template.py) (made with `makemigrations --empty`) and [notifications 0002](../apps/notifications/migrations/0002_add_otp_fields.py).

**Modified:** [requirements/base.txt](../requirements/base.txt) (3 pins), [config/settings/base.py](../config/settings/base.py), [development.py](../config/settings/development.py), [test.py](../config/settings/test.py), [config/urls.py](../config/urls.py), [apps/core/exceptions.py](../apps/core/exceptions.py), [apps/core/logging.py](../apps/core/logging.py), [apps/clients/apps.py](../apps/clients/apps.py), [apps/email_templates/services.py](../apps/email_templates/services.py) and [views.py](../apps/email_templates/views.py), [apps/notifications/models.py](../apps/notifications/models.py), [services.py](../apps/notifications/services.py), [tasks.py](../apps/notifications/tasks.py), [views.py](../apps/notifications/views.py), [docker-compose.yml](../docker-compose.yml), [.env.example](../.env.example), [load_tests/isolation_check.py](../load_tests/isolation_check.py) and [README.md](../load_tests/README.md), two kept tests ([test_api_docs.py](../tests/api/test_api_docs.py): the 2 OTP endpoints added to the expected list, as its docstring asks; [test_template_services.py](../tests/unit/test_template_services.py): "saves nothing" scoped to the client), [phases.md](phases.md) (Phase 3 ticked with evidence, status 🟨), [architecture.md](architecture.md) §13 (rows for `REDIS_RETRY_ATTEMPTS`, `THROTTLE_RATE_*`, `OTP_PURPOSES`; no decision changed).

**Decisions:** see §3 (2026-12-09) and the choices to confirm, items 45 to 47.

**Commands and results:**
- `pip install cryptography==51.0.1 cffi==2.1.1 pycparser==3.12` into `.venv`: Fernet works (Smart App Control did not block it). The worker image has cryptography 51.0.1 too.
- `ruff check .`, `ruff format --check .` (132 files), `makemigrations --check`, `manage.py check`: all clean. `migrate` on the dev database applied both new migrations.
- `docker compose up -d --build worker-otp worker-bulk`: both workers ready; the API and the workers have the same OTP key fingerprints (keys never printed), workers on `redis:6379/2`.
- Kept suite: 608 passed before, 2 failed after the first change (both the expected updates above), then 608 passed; with the 59 temporary tests, 667 passed; after deleting them, 608 passed.
- Temporary tests (4 files: unit, api, integration, security; deleted with their .pyc files): 59 passed. 20 parallel wrong codes gave exactly 4 `otp_invalid`; 10 parallel right codes gave exactly 1 success; the code was absent from Redis dbs 10–12, the broker message, every table, every log record and every response.
- Live acceptance (scratchpad script, API `runserver 127.0.0.1:8001`, port 8000 belongs to another project; workers on SMTP; Mailpit): criteria 1 to 6 passed (details in phases.md). The server was stopped afterwards.
- `isolation_check.py --bulk 200 --otp 5` with the workers on the fake provider (500 ms): 5 real OTPs sent while 149 standard emails still waited, 0 failed, exit 0 (noted, not claimed). The workers were then put back on SMTP.
- Redis unreachable: our client fails after 2.0 s (`service_unavailable`), redis-py's default client after 26.0 s on this machine.
- Before/after check: OpenAPI schema 0 lines removed, 99 added (only `/api/v1/otp/send/`, `/api/v1/otp/verify/` and their 4 components). `diff -r` against the before copy: 19 files modified, 6 new paths, nothing deleted; every removed line was reviewed (docstrings, the `deliver()` refactor, the `resolve()` query, test settings `CACHES`, the 2 test assertions).

**Open:** items 45 to 47; the user commits Phase 3; items 41, 39, 29 unchanged.

### 2026-12-08: Interim logging with IDs (item 40)

**Asked:** "(b) a small logging setup now that prints IDs (structlog replaces it in Phase 5). Do this, and we commit manually." Item 41 (ports) was not answered, so nothing changed there.

**Created:** [apps/core/logging.py](../apps/core/logging.py).

**Modified:** [config/settings/base.py](../config/settings/base.py) (`LOG_LEVEL`, `LOGGING`), [config/settings/test.py](../config/settings/test.py) (`LOGGING` keeping caplog as before), [.env.example](../.env.example) (`LOG_LEVEL`), [architecture.md](architecture.md) (§12.1 tree, §13 `LOG_LEVEL` row, §14 interim log format), [phases.md](phases.md) (Phase 2 known-gap note, Phase 5 structlog task).

**Temporary test (rules.md golden rule 8):** `tests/unit/test_tmp_logging.py`: extras follow the message in call order; no extras, no change; a line break in a value is escaped; the traceback comes after the IDs; formatting adds no fields to the record; test settings keep caplog working; development settings print INFO and WARNING lines with IDs (subprocess). **7 passed in 3.81 s**, then deleted.

**Commands and results:** `ruff check .` and `ruff format` clean (120 files); `manage.py check` no issues; full suite with the temporary file 615 passed (202 s, while the machine was busy), then the kept suite alone **608 passed in 70 s** (slowest: the subprocess tests, 3.6 to 4.6 s each). Workers rebuilt and ready. One email (dev row `c125c866-9e28-428a-9742-28b986387002`, recipient `phase2-logging@example.com`): the API printed `notification_created notification_id=... client_id=... template_name=welcome template_version=1` and `notification_queued notification_id=... task=notifications.send_email`; `worker-bulk` printed `email_sent notification_id=... provider=smtp duration_ms=173` once (no duplicate); status `SENT`. No git commands.

**Open:** item 41 (ports), item 39, Phase 3 go-ahead; the user commits Phase 2.

**Scan:** no manual changes (18:02 IST).

### 2026-12-08: Phase 2 rechecked against the docs

**Asked:** "recheck Phase 2 with the docs, so nothing is missing"; "take your time".

**How:** an independent general-purpose agent (read-only, no git, no `.env`) compared prd.md, architecture.md, rules.md and phases.md with the code and the running stack, without being told the assistant's conclusions. In parallel the assistant checked the live state (resolved compose config, `celery inspect active_queues`, Redis `CONFIG GET` and keys) and the failure cases against Phase 4. Every agent finding was then verified by the assistant (cited lines read; Celery `worker_redirect_stdouts` True at WARNING and the bare `notification_publish_failed` line reproduced) before changing anything.

**Result:** no Phase 2 requirement missing (FR-2.1 async, FR-2.7, FR-5.1 to 5.4 and tasks 2.1 to 2.5 all met). 18 should-fix items (latent issues, stale text) and 12 notes. Fixed now: see §3 "Phase 2 recheck fixes". Asked: items 40 (logs with IDs) and 41 (local ports). Noted for later: items 42 to 44.

**Modified:** [config/settings/base.py](../config/settings/base.py), [config/celery.py](../config/celery.py), [apps/notifications/routing.py](../apps/notifications/routing.py), [apps/notifications/apps.py](../apps/notifications/apps.py), [apps/notifications/services.py](../apps/notifications/services.py), [apps/notifications/views.py](../apps/notifications/views.py), [apps/providers/console.py](../apps/providers/console.py), [apps/providers/registry.py](../apps/providers/registry.py), [apps/email_templates/rendering.py](../apps/email_templates/rendering.py), [docker-compose.yml](../docker-compose.yml), [.env.example](../.env.example), [pyproject.toml](../pyproject.toml), [pytest.ini](../pytest.ini), [requirements/development.txt](../requirements/development.txt) (comments only in the last three), [architecture.md](architecture.md), [rules.md](rules.md), [phases.md](phases.md), and this file's status, snapshot and next steps (stale lines found by the agent).

**Temporary test (rules.md golden rule 8):** `tests/unit/test_tmp_recheck.py`: routing matches the enums; a Kind without a task and a Priority without a broker priority each stop startup; `ready()` runs the check; worker stdout is not redirected. **5 passed in 0.14 s**, then deleted.

**Commands and results:** `ruff check .` and `ruff format` clean (119 files); `manage.py check` no issues; `makemigrations --check` no changes; `spectacular --fail-on-warn` exit 0; full suite 613 passed (608 kept + 5 temporary); workers rebuilt and recreated: both ready (the new startup check passed in the containers), stop timeout 40 s, `SMTP_USER`/`SMTP_PASSWORD` empty; one email through `worker-bulk` to Mailpit: `SENT`, Message-ID matches (dev row `bc1354a8-b885-4008-8477-8b7cd6efb08e`). No git commands.

**Open:** items 39 to 44; Phase 3 go-ahead.

**Scan:** no manual changes (17:12 IST).

### 2026-12-08: Task 2.5, acceptance run, Phase 2 done

**Asked:** "go ahead" (item 37, fake provider latency, and on to 2.5). Mid-request: "aaj phase 2 complete karna hai 19:00 IST se pehle" (finish Phase 2 before 19:00 IST today). Done at about 17:05 IST.

**Created:** [load_tests/isolation_check.py](../load_tests/isolation_check.py).

**Modified:**
- [apps/providers/fake.py](../apps/providers/fake.py): latency per send; docstring.
- [config/settings/base.py](../config/settings/base.py): `FAKE_PROVIDER_LATENCY_MS` (default 100).
- [docker-compose.yml](../docker-compose.yml): workers' `EMAIL_PROVIDER` from `WORKER_EMAIL_PROVIDER`, plus `FAKE_PROVIDER_LATENCY_MS`.
- [.env.example](../.env.example): `FAKE_PROVIDER_LATENCY_MS`, `WORKER_EMAIL_PROVIDER`.
- [load_tests/README.md](../load_tests/README.md): how to run the isolation check.
- [tests/unit/test_fake_provider.py](../tests/unit/test_fake_provider.py): docstring only.
- [architecture.md](architecture.md): §13 `WORKER_EMAIL_PROVIDER` row.
- [phases.md](phases.md): 2.5 ticked; Flower turned into a deferred note; evidence for acceptance 1 to 4; Phase 2 ✅ Done (2026-12-08).

**Temporary test (rules.md golden rule 8):** `tests/unit/test_tmp_fake_latency.py`: the send waits the set latency (200 ms), 0 never sleeps, the value is read per send, four parallel 300 ms sends overlap (under 0.9 s), and test settings keep 0. **5 passed in 1.61 s**, then deleted.

**Acceptance run (workers in Docker, development stack):**
1. Workers on fake at 2000 ms: five POSTs through the full Django stack (in-process DRF client with `HTTP_HOST=localhost`, a key rotated in memory for client `isolation-check`, never printed) answered `202 QUEUED` in 541 (cold), 21, 22, 25 and 26 ms; sends took 2025 to 2038 ms; all `SENT` with fake message IDs.
2. Workers stopped, one standard and one OTP-kind published: Redis db 0 held `notifications.send_email` only in `bulk\x06\x163` and `notifications.send_otp_email` only in `otp`.
3. Passed earlier the same day on the real containers (2.4 work log).
4. Workers on fake at 500 ms, `python load_tests/isolation_check.py` twice. Run 7b940564: 1000 queued in 25.3 s; 809 waiting when the OTPs were queued, 777 when they were done; OTP queue wait min 846, median 2946, max 3904 ms; OTP queued to sent median 3568 ms; bulk 1000 in 127.5 s (7.8/s); 0 failed. Run 1bd5426d: 808 and 768 waiting; OTP queue wait min 1352, median 2568, max 3436 ms; bulk 117.4 s (8.5/s); 0 failed. The other project's `autoclip:full` container had stopped before the second run, so CPU load was not the cause; Celery's per-task DB reconnect is (item 39).

**Commands and results:** `docker compose up -d --build` with `WORKER_EMAIL_PROVIDER=fake` (2000, then 500 ms), then back to `smtp` (both workers confirmed `provider=smtp`); `ruff check .` and `ruff format --check .` clean (118 files); `makemigrations --check` no changes; kept suite **608 passed**. No git commands.

**Left behind:** both workers running on Mailpit. Dev database: client `isolation-check` (its key was rotated, so nothing outside the check knows it), template `isolation_check`, 2,020 isolation-check notifications, 5 `acc1-*` and 2 `acc2-*` rows, all to `@example.com` through the fake provider.

**Open:** item 39; Phase 3 go-ahead.

**Scan:** no manual changes (16:45 IST).

### 2026-12-08: Fake provider latency explained; dashboard deferred

**Asked:** what fake provider latency is for (item 37); a queue dashboard is wanted, but after all phases.

**Decisions:** item 38 deferred to after Phase 6. Item 37 explained (without latency the fake provider answers at once, so neither acceptance 1 nor the 2.5 backlog can be shown), still awaiting a yes.

**Modified:** only this file. **Commands:** `find` (scan), `date`. No git commands.

**Scan:** no manual changes (16:34 IST).

### 2026-12-08: Task 2.4, dedicated worker containers

**Asked:** "a" (item 36: a development Dockerfile now). Mid-request: "What's the status?" (answered in chat).

**Created:** [Dockerfile](../Dockerfile), [.dockerignore](../.dockerignore).

**Modified:**
- [docker-compose.yml](../docker-compose.yml): `x-worker` anchor, `worker-otp`, `worker-bulk`; header comment.
- [requirements/base.txt](../requirements/base.txt) and [requirements/development.txt](../requirements/development.txt): `packaging==26.3` moved to base (see §3).
- [.env.example](../.env.example): `WORKER_OTP_CONCURRENCY`, `WORKER_BULK_CONCURRENCY`.
- [architecture.md](architecture.md): §12.1 tree (Dockerfile, .dockerignore), §13 worker concurrency row.
- [rules.md](rules.md): §11 common commands, the worker command.
- [phases.md](phases.md): 2.4 ticked (Flower left unticked, optional); Phase 2 "2.1 to 2.4 done".

**Commands and results:**
- From a container, `pg_isready -h host.docker.internal -p 5432`: accepting connections.
- `docker compose build worker-otp`: the first build ran past 10 minutes (pulling python:3.14-slim) and finished in the background; the image is 318 MB, Python 3.14.10, user `notifyx`, no `.env`, `.venv` or tests inside.
- First `docker compose up -d worker-otp worker-bulk`: both crash-looped with `ModuleNotFoundError: No module named 'packaging'` (kombu Redis transport). Stopped them, moved the pin, rebuilt; the image then imported `kombu.transport.redis`.
- Workers ready: `otp@…` concurrency 4 (prefork), queue `otp` only; `bulk@…` concurrency 8, queues `bulk` and `maintenance`; both list `notifications.send_email` and `notifications.send_otp_email`. `celery inspect stats`: prefetch_count 4 (otp, 1 × 4) and 32 (bulk, 4 × 8).
- End to end through Docker: `create_notification()` on the host → `worker-bulk` → `SENT`, 1 attempt; Mailpit shows "Hi Docker worker" with the same Message-ID. So the containers reach the host database (pg_hba allowed it) and Mailpit.
- **Acceptance criterion 3 on the real containers:** with `worker-bulk` stopped, an OTP-kind notification was published and `worker-otp` sent it (`SENT`, in Mailpit) while a standard one stayed `QUEUED`. After `docker compose start worker-bulk`, the standard one was sent from the backlog (nothing lost; Redis `unacked` empty).
- Startup times: banner to "Connected" took 14 to 16 s on the first start, 2 min 39 s on one restart while another project's container (`autoclip:full`, about 218% CPU, not NotifyX) was busy, and 10 s (28 s restart to ready) when measured again.
- `ruff check .` clean; `docker compose config --quiet` OK. No Python code changed, so the kept suite was not re-run.
- No git commands.

**Left behind on purpose:** both worker containers keep running (`restart: unless-stopped`; stop with `docker compose stop worker-otp worker-bulk`). Dev database rows from the checks: `c51e7fed-eef3-4ba3-8885-a263767cfbfc` (Docker worker), `ad179f7d-e69c-467f-a716-dc560cc9795b` (standard, bulk down), `d4e3a474-80ce-43b9-8ab8-19250b55171d` (OTP kind, bulk down), all `SENT` to `@example.com` addresses in Mailpit.

**Open:** items 37 and 38.

**Scan:** no manual changes (13:26 IST).

### 2026-12-08: Task 2.3, tasks and async flow

**Asked:** "Go with your proposals" (items 32 and 35), "yes true" (temporary worker test plus a Mailpit check), "haa start with 2.3".

**Created:** [apps/notifications/tasks.py](../apps/notifications/tasks.py).

**Modified:**
- [apps/notifications/services.py](../apps/notifications/services.py): `publish()`; `create_notification()` registers it with `on_commit`; `send_now()` removed; docstrings.
- [apps/notifications/views.py](../apps/notifications/views.py): POST no longer sends; docstring.
- [config/settings/base.py](../config/settings/base.py): `CELERY_TASK_PUBLISH_RETRY = False`.
- Kept Phase 1 tests (item 35): [tests/api/test_notification_api.py](../tests/api/test_notification_api.py) (new `post_and_send` fixture; 4 tests updated; the create test runs with real commits, because inside a test transaction `on_commit` runs only after the response), [tests/security/test_delivery_privacy.py](../tests/security/test_delivery_privacy.py) (2 tests), [tests/unit/test_deliver.py](../tests/unit/test_deliver.py) (`send_now` tests removed). Dead `testing-strategy.md` links removed from [tests/conftest.py](../tests/conftest.py), [tests/factories.py](../tests/factories.py) and [tests/unit/test_fake_provider.py](../tests/unit/test_fake_provider.py).
- [architecture.md](architecture.md): §5.1 sequence (QUEUED before publish, fast path and relay), §6 diagram and table, §9 `task_publish_retry` row and relay steps, §10 response example `QUEUED`.
- [phases.md](phases.md): 2.3 ticked; Phase 2 "2.1 to 2.3 done"; known-gap note says `QUEUED`.
- [prd.md](prd.md): Last updated 2026-12-08 (missed in the earlier testing-rules edit).

**Temporary test (rules.md golden rule 8):** `tests/integration/test_tmp_phase2_async.py`, 13 checks with a real embedded Celery worker (solo pool), the test Redis and PostgreSQL: worker finds both tasks; POST → 202 `QUEUED` → worker → `SENT`, one send, timestamps in order; POST under 1 s with a 2 s provider; OTP delivered with only the `otp` worker running while the standard row stays `QUEUED` (acceptance 3 in spirit); duplicate task sends once; routing by kind and priority order (HIGH 0 before LOW 6); `publish()` only takes PENDING rows; broker error → WARNING, row `QUEUED`; rollback publishes nothing; inside a transaction publish waits for the commit; logs carry IDs only. Last run **13 passed in 23.15 s**, then the file was deleted. First runs: one check failed because autodiscovery is lazy (moved inside a worker), and an SMTP unit test then failed because the embedded worker had set the root log level to ERROR (the check now restores logging). Stale `__pycache__` files of the deleted test files (and of an older `test_tmp_depth_probe`) were removed.

**Manual Mailpit check:** a real worker on Windows (`python -m celery -A config worker -P solo -Q otp,bulk,maintenance`, development settings) listed both tasks and the three queues with their own exchanges. `create_notification()` for client `demo1`, template `welcome`, recipient `phase2-check@example.com` returned `QUEUED` in 326 ms; the worker sent it in 0.27 s: `SENT`, 1 attempt, queue wait 315 ms. Mailpit shows one email "Hi Phase 2 check" with the same Message-ID as `provider_message_id` (`179671564827.29132.13733361080642467796@notifyx.local`). This left one notification row (`4902c027-49fa-4d64-b027-66cfbfcdd0d5`) in the dev database. The worker was stopped; no process left.

**Commands and results:** dead-port publish check (kombu `OperationalError`, 4.18 s, retry off); `ruff check .` and `ruff format --check .` clean (117 files); `makemigrations --check` no changes; kept suite **608 passed** (26.5 s; 621 with the temporary file).

**Mistake:** one command also ran `git --version`, against rules.md §2.5. It only prints the installed version and did not touch the repository; no other git command was run.

**Open:** items 36 and 37.

**Scan:** no manual changes (12:56 IST).

### 2026-12-08: Phase 1 tests and load tests kept; task 2.3 explained

**Asked:** keep both (the Phase 1 test suite and the Locust load tests; do not delete the Phase 1 tests), and explain task 2.3.

**Decisions:** items 33 and 34 answered "keep". New item 35 (Phase 1 tests that expect a synchronous send) raised with item 32 while explaining 2.3.

**Modified:** only this file. Outside the repo, the assistant's "temporary test files" memory now says the Phase 1 suite stays.

**Commands:** `find` (scan), `date`, `grep` over `tests/` to list the tests 2.3 affects. No tests run, no git commands.

**Scan:** no manual changes (12:35 IST).

### 2026-12-08: Testing rules removed; test files are temporary

**Asked:** delete the test files and their rules from all md files and write no testing rules anywhere; add one rule: the assistant may make test files in a request, then deletes them at the end of that request and gives their output in chat. Mid-request: "yeh 4 files delete kardo" (the four Phase 2 test files).

**Deleted:**
- `tests/unit/test_celery_app.py`, `tests/unit/test_routing.py`, `tests/unit/test_retry_settings.py`, `tests/integration/test_queue_routing.py`, after one last run: **31 passed** in 10.9 s.
- `documentation/testing-strategy.md`.

**Modified:**
- [rules.md](rules.md): golden rule 8 is now "Test files are temporary". Removed the TDD loop (§2.1), the pytest step and "tests pass" (§2.1), "add or modify tests" (§2.2), "never delete or weaken tests" (§2.4), the test-tool rows (§3.1), the testing rows of §3.2 (moto, manage.py test, fakeredis/freezegun; SQLite and eager Celery reworded without tests), test tooling in §3.3, the cross-tenant test line (§4), all of §10 "Testing rules" (§11 to §13 renumbered to §10 to §12; no other doc linked them), pytest in §10/§11, and the pytest commands. §12 claims now point to an acceptance check or a benchmark run.
- [prd.md](prd.md): FR-9.4 and §8.5 (NFR-Q1 to Q5) removed; FR-9.5 CI runs lint, the migration check and the Docker build; pytest out of the stack; the testing risk row removed; "tested" wording changed.
- [architecture.md](architecture.md): test-tool rows and the testing-strategy note removed from §2; the test Redis databases row (§8) and the `TEST_REDIS_URL`/`E2E_BASE_URL` rows (§13) removed; `pytest.ini`, `tests/`, `settings/test.py` and `testing-strategy.md` out of the §12.1 tree; D15 withdrawn; the priority-order note now records the real-Redis check of 2026-12-08. Last updated 2026-12-08.
- [phases.md](phases.md): definition of done without test, pytest and coverage lines; task 1.2 replaced by a one-line note; Phase 1 evidence names no test files; "test" wording in 2.5, Phase 2 criterion 2, 3.x, Phase 3 criterion 6 and Phase 4 changed to "check"; Phase 6 CI without tests and coverage; claim table without "automated testing".
- [load_tests/README.md](../load_tests/README.md): link now points to phases.md task 6.3.
- Code comments: [apps/providers/fake.py](../apps/providers/fake.py) and [config/settings/test.py](../config/settings/test.py) no longer link to the deleted doc.
- Outside the repo: the assistant's Claude Code memory got a "temporary test files" note, and its project-docs note no longer lists testing-strategy.md.

**Commands:** `find` (scan), the four test files run once with `python -m pytest` (31 passed) and then `rm`; doc edits through a checked replace script in the session scratchpad (each old text had to match exactly once); `grep` checks: no links to `testing-strategy`, `NFR-Q`, `FR-9.4` or the old rules §10 to §13 remain in the edited docs; `ruff check .` and `ruff format --check .` clean (116 files). The Phase 1 suite was not re-run (only comments changed in code). No git commands.

**Open:** items 32, 33 and 34.

**Scan:** no manual changes (11:54 IST).

### 2026-12-08: Phase 2 started, tasks 2.1 and 2.2

**Asked:** "I will go with option A. Now let's start work on option A." (Celery, item 30.) Mid-task, the user asked why the test files were created (item 31).

**Created:**
- [config/celery.py](../config/celery.py), [docker/redis/redis.conf](../docker/redis/redis.conf), [apps/notifications/routing.py](../apps/notifications/routing.py), [apps/notifications/retry.py](../apps/notifications/retry.py).
- Tests (TDD): [tests/unit/test_celery_app.py](../tests/unit/test_celery_app.py) (10), [tests/unit/test_routing.py](../tests/unit/test_routing.py) (11), [tests/unit/test_retry_settings.py](../tests/unit/test_retry_settings.py) (7, two of them start Django in a subprocess), [tests/integration/test_queue_routing.py](../tests/integration/test_queue_routing.py) (3, broker inspection).

**Modified:**
- [config/__init__.py](../config/__init__.py) (was empty): exposes `celery_app`.
- [config/settings/base.py](../config/settings/base.py): imports `routing`; new CELERY block and `RETRY_BACKOFF_MAX_SECONDS`.
- [apps/notifications/apps.py](../apps/notifications/apps.py): `ready()` runs the retry cap check.
- [docker-compose.yml](../docker-compose.yml): redis runs with the mounted `redis.conf`.
- [.env.example](../.env.example): `CELERY_BROKER_URL`, `RETRY_BACKOFF_MAX_SECONDS`.
- [phases.md](phases.md): 2.1 and 2.2 ticked; Phase 2 "In progress".

**Decisions:** see §3 (2026-12-08 rows).

**Commands and results:**
- New unit tests first failed at collection (`ModuleNotFoundError: apps.notifications.retry`), then 28 passed after the code. The integration file was first run after the code (3 passed).
- Mutation check: queues without their own exchange still routed correctly on Redis (Celery fills in the routing key), so only the unit test that enforces the explicit setup failed; `routing.py` restored and checked.
- Docker Desktop was not running; the assistant launched it. `docker compose up -d redis` recreated `notifyx-redis-1` (healthy). `CONFIG GET`: `maxmemory-policy noeviction`, `appendonly yes`, `appendfsync everysec`, `protected-mode no`; `/data` has `appendonlydir` and `dump.rdb`. The old Redis data was dev/test only.
- `ruff check .` and `ruff format --check .` clean (120 files); `makemigrations --check` no changes; full suite `python -m pytest --cov=apps`: **643 passed**, coverage 100% (962 statements, 148 branches), 35 s.
- No git commands.

**Open:** items 31 and 32; task 2.3 not started.

**Scan:** no manual changes (11:37 IST).

### 2026-12-08: Response style rules added

**Asked:** add the pasted "Response style" table to the instructions and rules for every response.

**Modified:**
- [rules.md](rules.md): new golden rule 13 "Follow the response style", and new §2.7 "Response style" with the table (get to the point, no over-explaining, simple words, Hinglish in chat, English in the repo, no long paragraphs, points and tables, proper spacing, crisp, no em-dashes). The pasted table's garbled rows ("1-1-1", "I No over-explain", "e easy words") were cleaned up.
- Outside the repo: the assistant's own Claude Code memory got a matching "response style" note, so new sessions apply it.

**Decisions:** new text in the docs avoids em-dashes, so this and later work-log headings use a colon. Existing em-dashes in the docs were left unchanged.

**Correction:** the previous entry and the old "Last repository scan" said "05:46 IST". That was UTC; the real time was 11:16 IST (`TZ=Asia/Kolkata date` falls back to UTC in Git Bash).

**Commands:** `find` (scan), `date`. No code changed, so no tests were run. No git commands.

**Scan:** no manual changes (11:21 IST).

### 2026-12-08 — Test-file scope removed from the phases and next tasks

**Asked:** "update the md files and remove the tests file scope from each phases and next tasks."

**Modified:**
- [phases.md](phases.md):
  - Removed the **Tests** section from all six phases, and the "Testing focus" column (progress table) and lines (each phase header).
  - Definition of done now reads "built test-first … and its tests pass" instead of "every test listed under the phase's Tests heading".
  - Phase 2: dropped the "write a test for ordering" sentence (2.2) and task 2.5 "Celery test setup". The isolation smoke test is now 2.5, and the known-gap note no longer mentions a test.
  - Phase 4: dropped 4.1 "Reproduce the gap first" (renumbered 4.2–4.7 → 4.1–4.6), the "unit-tested with Stubber" note and the Stubber-tests bullet.
  - Phase 5: the SNS test-fixtures bullet became "one real end-to-end webhook check through a tunnel".
  - Phase 6: dropped "test end to end" from the goal and the CI E2E job. 6.2 is now "Health endpoints" (test gaps, coverage task and e2e tests removed).
  - Claim checklist: test-file evidence replaced by the phase acceptance criteria.
  - Last updated 2026-12-08.
- [testing-strategy.md](testing-strategy.md): removed §18 "Phase-by-phase testing plan", renumbered §19 TDD → §18 and §20 References → §19, fixed the §1 reference; Last updated 2026-12-08.
- [rules.md](rules.md): link to the TDD loop updated to `testing-strategy.md §18`; Last updated 2026-12-08. No rule text changed.

**Kept on purpose:**
- Phase 1's ticked tasks and acceptance evidence, which record finished work.
- The acceptance criteria, CI test and coverage steps, and Locust load tests (6.3, needed for benchmarks.md).
- The TDD and testing rules in rules.md, and testing-strategy.md apart from §18.
- prd.md (FR-9.4, NFR-Q1–Q5 still require tests at every layer; prd.md edits are ask-first) and architecture.md.

**Commands:** `find` (scan), `grep` checks: no `### Tests`, "Testing focus" or stale `#19-`/`#20-` anchors are left, and task numbers are continuous. No code changed, so no tests were run. No git commands.

**Open:** whether the user also wants the TDD rule relaxed (next steps item 4).

**Scan:** no manual changes (05:46 IST; only `.ruff_cache/` files were newer than memory.md).


### 2026-12-04 — Phase 1 task 1.8: API docs (drf-spectacular); Phase 1 complete

**Asked:** "Commit done" (the user committed task 1.7 as `0ccb72b` on `main`; pre-commit hooks passed; LF→CRLF warnings only), then "have aagad no plan batado aje phase 01 complete kari devano che".

**Created:** [apps/clients/schema.py](../apps/clients/schema.py) (ApiKeyAuth scheme), [tests/api/test_api_docs.py](../tests/api/test_api_docs.py) (9 tests: every endpoint listed, security on every operation, request/response shapes, filters, docs open with or without a wrong key, Swagger UI pinned, `spectacular --fail-on-warn`).

**Modified:** [requirements/base.txt](../requirements/base.txt) (drf-spectacular 0.30.0, attrs, inflection, jsonschema, jsonschema-specifications, referencing, rpds-py, uritemplate, PyYAML), [requirements/development.txt](../requirements/development.txt) (PyYAML pin moved out), [config/settings/base.py](../config/settings/base.py) (app, schema class, `SPECTACULAR_SETTINGS`), [config/urls.py](../config/urls.py), [apps/clients/apps.py](../apps/clients/apps.py) (`ready()` loads the extension), `@extend_schema` in [apps/notifications/views.py](../apps/notifications/views.py) and [apps/email_templates/views.py](../apps/email_templates/views.py). Docs: [phases.md](phases.md) (1.8 ticked; evidence under each acceptance criterion; Phase 1 ✅ Done), [architecture.md](architecture.md) §10 (docs open) and §12.1 (`send_now`).

**Commands and results:**
- `pip install --dry-run -r requirements/development.txt`: nothing to install (every pin matches `.venv`).
- TDD: the docs tests failed first (no URLs, unknown command), then 7/9 passed; POST/PUT showed no request body until `@extend_schema`, then 9/9. Mutation: with the auth extension disabled, drf-spectacular warned "could not resolve authenticator", and both the security test and the `--fail-on-warn` test failed; restored.
- `ruff format .` (1 file reformatted), `ruff check .`: all checks passed.
- `python -m pytest --cov=apps`: **612 passed**, coverage **100%** (943 statements, 146 branches). Layers: unit 438, api 118, security 54, integration 2.
- `manage.py spectacular --fail-on-warn` with the development and test settings: OK (4 paths). `makemigrations --check --dry-run`: no changes. `manage.py check`: no issues.
- The user's running `runserver` answered 404 on `/api/schema/` and `/api/docs/`: it had not reloaded the new settings and URLs. Needs a restart.
- **Acceptance criterion 1**, with the compose container: `POSTGRES_PORT=5433 docker compose up -d postgres mailpit` (container healthy, published on 5433), `migrate` applied every migration on the fresh DB, `create_api_client demo` created the client (key line not shown). Then `docker compose stop postgres`.

**Phase 1 Definition of Done:** all task boxes ticked; criteria 1–5 demonstrated with their evidence in phases.md; the listed Phase 1 tests exist and pass; full suite, ruff and migrations clean; coverage 100% (not dropped); new settings in `.env.example` and architecture §13 (1.7; 1.8 adds none from the environment); deviations written back (docs open, `send_now`); no secrets in the user's commit (`git status` showed no `.env`; the detect-private-key hook passed); Phase 1 status ✅.

**Scan:** no manual file changes at the start (17:58 IST). No git commands by the assistant.


### 2026-12-04 — Task 1.8 approvals; package installed in `.venv`

**Asked:** "commit kari next task start kariye ne", then "haa package ni manjuri che" and "have eni pachi 1.8 start kariye ne". Answered through a question dialog: the user commits task 1.7 themselves; `/api/docs/` stays open (recommended option).

**Done:**
- `pip download` (wheels only, into a separate scratchpad folder) to read the metadata: drf-spectacular 0.30.0 lists Django 6.0 and Python 3.14; `rpds-py` and `PyYAML` have cp314 Windows wheels.
- `python -m pip install drf-spectacular==0.30.0` into `.venv`: installed attrs 26.1.0, drf-spectacular 0.30.0, inflection 0.5.1, jsonschema 4.26.0, jsonschema-specifications 2025.9.1, referencing 0.37.0, rpds-py 2026.9.1 and uritemplate 4.2.0. `import drf_spectacular`, `import rpds, jsonschema` and `yaml.__with_libyaml__` all work under Smart App Control.

**Not done yet:** no repository file changed for 1.8 (requirements, settings, URLs, tests), so the user's commit of 1.7 doesn't pick up half of 1.8. Waiting for the user's word that 1.7 is committed.

**Scan:** no manual changes (17:05 IST). **Commands run:** `find`, `date`, `pip index versions`, `pip install --dry-run`, `pip download`, `unzip -p` (METADATA), `pip install`, `pip show`/`pip freeze`, `python -c` import checks. No git commands. Only this file changed.


### 2026-12-04 — Phase 1 acceptance criterion 2 demonstrated (Mailpit)

**Asked:** the user pasted their demo run, then asked "have aagad su karvanu che?".

**Result (run by the user in cmd.exe, dev settings, native PostgreSQL 18, client `demo1`):**
- `POST /api/v1/templates/` `welcome` → 201, version 1.
- `POST /api/v1/notifications/` → `202 {"status": "SENT"}`.
- `GET` detail → `SENT`, `attempt_count` 1, `last_error_code` null, `provider_message_id` `…@notifyx.local`. Timestamps are ordered: created 16:58:06.999, queued 07.039, processing 07.042, sent 08.560 IST.
- Checked by the assistant through the Mailpit API: "Hi Asha" from `no-reply@notifyx.local` to `test@example.com`, with a Message-ID equal to `provider_message_id`. **Acceptance criterion 2 is met.** Criteria 3–5 are covered by tests (`test_template_api.py`/`test_email_renderer.py`, `security/test_api_permissions.py`, `security/test_template_sandbox.py`). Criterion 1 ran against the native PostgreSQL rather than the compose container.
- The user's first GET used the literal `<id>`; cmd treats `<` as input redirection ("The system cannot find the file specified"). The placeholder in the assistant's instructions caused it.
- Send time in that request was about 1.5 s (processing → sent). Measured here: `socket.getfqdn()` 0.11 s on its first call, an SMTP send to Mailpit 0.29 s the first time and 0.10 s after that. The cause of the 1.5 s in runserver wasn't determined; from Phase 2 the send runs in a worker, not in the request.

**Commands run:** `find`, `date`, `curl` to the Mailpit API, a `socket.getfqdn()` timing, and two timed `SMTPProvider` sends to Mailpit under the test settings (`timing check 1/2`, to `demo@example.com`). No git commands. Only this file changed.

### 2026-12-04 — Acceptance demo: "JSON parse error" and "Invalid API key" in cmd.exe

**Asked:** "Check": the user's demo output. `create_api_client demo` worked; `POST /api/v1/templates/` gave `400 validation_error` "JSON parse error"; `POST /api/v1/notifications/` gave `401 authentication_failed`.

**Manual change (reported by the user, not a file):** the user ran `migrate` and `create_api_client demo` on the development database, so the dev DB is now migrated (the 2026-11-20 note said it wasn't). The key itself is not recorded here.

**Findings:**
- The prompt was cmd.exe, but the commands given were written for Git Bash. cmd doesn't treat `'...'` as quotes, so the inner `"` were stripped and the server received `'{name:welcome,...}'`. Verified with a scratchpad `.bat` that prints what a program receives: single quotes → `'{name:welcome,subject:Hi {{ name }},...}'`; escaped double quotes (`"{\"name\":\"welcome\",...}"`) → valid JSON.
- The 401 was the literal placeholder `KEY` in the second command.
- Both errors came back as the proper envelope; nothing is wrong in the code.

**Given to the user:** cmd versions of the commands, with `set KEY=...` and `%KEY%` so the key is pasted only once.

**Commands run:** `find`, `date`, and `cmd.exe` running a scratchpad `.bat` (python printing its argv). No requests to the user's server, no database changes, no git commands. Only this file changed.

### 2026-12-04 — Phase 1 task 1.7: providers and basic sending (`apps/providers`)

**Asked:** "start karo" (task 1.7; decisions 23–28 approved). Mid-task: "For email sending use this type of the functions", with the other project's `email_service.py` (item 29).

**Created:**
- `apps/providers/` with `python manage.py startapp providers apps\providers`, then fixed to the conventions (`apps.py` name and label, `tests.py` deleted, placeholders replaced): [base.py](../apps/providers/base.py), [fake.py](../apps/providers/fake.py), [console.py](../apps/providers/console.py), [smtp.py](../apps/providers/smtp.py), [registry.py](../apps/providers/registry.py). `models.py`, `admin.py` and `views.py` are one-line Phase 5 placeholders.
- Tests: [test_provider_base.py](../tests/unit/test_provider_base.py), [test_fake_provider.py](../tests/unit/test_fake_provider.py), [test_provider_registry.py](../tests/unit/test_provider_registry.py), [test_console_provider.py](../tests/unit/test_console_provider.py), [test_smtp_provider.py](../tests/unit/test_smtp_provider.py) (`smtplib.SMTP` mocked with autospec; 18 failure cases), [test_production_settings.py](../tests/unit/test_production_settings.py) (subprocess import), [test_deliver.py](../tests/unit/test_deliver.py), [test_delivery_privacy.py](../tests/security/test_delivery_privacy.py).

**Modified:**
- [apps/notifications/services.py](../apps/notifications/services.py): `send_now()`, `deliver()` and helpers.
- [apps/notifications/views.py](../apps/notifications/views.py): POST calls `send_now()` and returns the refreshed status.
- [config/settings/base.py](../config/settings/base.py): `apps.providers`, `EMAIL_PROVIDER`, `DEFAULT_FROM_EMAIL`, `SMTP_*`, `SMTP_TIMEOUT_SECONDS`. [test.py](../config/settings/test.py): pinned SMTP values. [production.py](../config/settings/production.py): provider guard.
- [tests/conftest.py](../tests/conftest.py): `fake_provider` fixture. [tests/helpers.py](../tests/helpers.py): `make_email_message()`. [test_notification_api.py](../tests/api/test_notification_api.py): POST and detail now expect `SENT` (a behavior change, decision 23), plus three new tests. [test_test_environment.py](../tests/unit/test_test_environment.py): SMTP holds no real account.
- [.env.example](../.env.example): email section. [architecture.md](architecture.md) §13: `SMTP_TIMEOUT_SECONDS` and the production provider rule (approved item 26). [phases.md](phases.md): 1.7 and the 1.2 fixture item ticked; Phase 1 status.

**Decisions:** see §3 (2026-12-04, implementation details). Found while reading Django 6.0's SMTP backend: its `close()` raises if QUIT fails, even after the server accepted the email, so `SMTPProvider` closes the connection itself.

**Commands and results:**
- TDD: the provider tests failed first (`ModuleNotFoundError: apps.providers.base`), then 71 passed. Two test bugs fixed on the way (the multipart container in `walk()`; `create_version` takes `name=`). Production guard: a mutation run with the check disabled gave 2 failures; the file was then restored.
- The `deliver` tests failed first (`ImportError: cannot import name 'deliver'`), then 26 passed. API tests: 4 failed before the view change, then 69 passed.
- `ruff format .` (3 files reformatted) and `ruff check .`: all checks passed; `ruff format --check .`: 111 files already formatted.
- `python -m pytest --cov=apps`: **603 passed**, coverage **100%** (930 statements, 146 branches). By layer: unit 438, api 109, security 54, integration 2.
- `makemigrations --check --dry-run` (development and test settings): no changes. `manage.py check`: no issues.
- Real SMTP check: `docker compose up -d mailpit`, then `SMTPProvider().send()` under the test settings (pinned to localhost:1025). The Mailpit API shows the message to `demo@example.com`; its Message-ID equals the returned `provider_message_id`.

**Not done:** the full acceptance demo through the API (criterion 2: migrate the dev DB, `create_api_client`, create a template, POST, see it in Mailpit, GET `SENT`) is left to the user; the assistant didn't migrate the dev DB or create a key. Item 29 awaits the user.

**Scan:** no manual changes at the start (15:54 IST). No git commands.

### 2026-12-04 — Task 1.7 decisions approved; why a providers app; what fake, console and smtp do

**Asked:** "6 questions na haa answer che" (yes to §4 items 23–28), then: why create a new app, and what are the fake, console and smtp providers for?

**Decisions:** items 23–28 approved as proposed (recorded in §3).

**Answer:** the providers app keeps "talk to the email server" apart from "notification state" (rules §4: providers never touch the database), and Phase 5 adds the `ProviderEvent` model and the SES webhook there, which need an app. The three providers are the same idea as Django's own `EMAIL_BACKEND` (`smtp`, `console`, `locmem`): `smtp` really sends (Mailpit in dev, Gmail or another server via `.env`); `console` prints the email in the terminal when Docker/Mailpit is off; `fake` sends nothing and counts sends per notification, so tests never reach a real inbox and can assert "sent once" or "failed".

**Scan:** no manual changes. Docker Desktop is running again; `notifyx-redis-1` is healthy.

**Commands run:** `find`, `date`, `docker ps`, `grep`, `sed`, and a python edit of this file. No git commands. Only this file changed.

### 2026-11-26 — Send like another project's email service? SMTP details from the user? (Q&A)

**Asked:** Can NotifyX send the way the user's other project does (an `email_service.py` pasted into chat: Django `EmailMessage` + `get_connection()`, an `EmailLog` row, an in-process thread pool)? And can the user provide the SMTP account to send from (`EMAIL_HOST=smtp.gmail.com`, port 587, TLS, user, password, `DEFAULT_FROM_EMAIL`)?

**Answer (no decision yet):**
- The send core of that file (Django `EmailMessage` + `get_connection()`) fits inside `SMTPProvider.send()`; proposed as item 27.
- The rest doesn't fit NotifyX's rules: `is_sent` instead of the state machine; an in-memory thread queue that loses jobs on restart (NotifyX uses Celery + outbox, Phase 2/4); one catch for every SMTP error, so no retry decision; no message id; the rendered body is stored (an OTP would be plaintext in the DB, golden rule 4); `str(e)` errors and recipients go to the DB, logs and the caller; Django file templates instead of the Jinja2 sandbox for client templates (D7); `except Exception: pass`.
- SMTP details: a single system account in `.env` already works with the 1.7 plan (Gmail included, with an App Password). A per-client SMTP account is a bigger product change; item 28.
- Checked: Django 6.0's `get_connection()` and the SMTP `EmailBackend` accept `host`, `port`, `username`, `password`, `use_tls`, `use_ssl` and `timeout` per call.

**Open:** items 23–28 in §4.

**Scan:** no manual changes.

**Commands run:** `find`, `date`, and a `python -c` check of Django's `get_connection` and `EmailBackend` signatures. No git commands. Only this file changed.

### 2026-11-26 — Why a providers app, and what SES is (Q&A)

**Asked:** Create `apps/providers` with Django's `startapp` (already the decided method, §3). Why do we need a providers app at all, instead of sending directly, as in a `utils.py` the user pasted from another project? What is SES, and why would we write `ses.py` if we send through SMTP?

**Answer (no decision yet):**
- The pasted file has no email-sending code (validation, OTP, token and rate-limit helpers only).
- The provider layer exists for: one Transient/Permanent error classification for the retry logic (Phase 4, D9); `provider_message_id`, which Django's `send_mail()` doesn't return (needed by the webhooks, Phase 5); `FakeProvider` send counting and fault injection (Phase 4 reliability tests); and swapping SMTP/SES/fake by setting without touching `deliver()`. It is an app because `ProviderEvent` and the SNS webhook live there in Phase 5.
- SMTP is a protocol; SES (Amazon Simple Email Service) is AWS's sending service. SES can be used through its own SMTP endpoint or through its API (boto3 `sesv2`). The overview and PRD FR-6.6 name SES for production; `ses.py` is task 4.6, not part of 1.7.
- SES API vs SES SMTP is a trade-off: the API returns the `MessageId` directly, gives structured error codes and uses IAM credentials. SES SMTP would need no `ses.py` and no boto3, but needs separate SMTP credentials and parsing of the reply. To decide before Phase 4.

**Manual change (detected by scan):** [apps/notifications/filters.py](../apps/notifications/filters.py) was saved at 16:50 IST, after this file. Its content matches the recorded behavior (IST for times without an offset; status, kind, recipient, created_after, created_before). `ruff format --check` and `ruff check` pass on it. The exact edit can't be seen without git; the user can tell if it was more than a re-save.

**Commands run:** `find`, `ls`, `date`, `sed`, `cat`, `awk`, `ruff format --check` and `ruff check` on that file. No git commands. Only this file changed.

### 2026-11-26 — Task 1.7 explained (no code yet)

**Asked:** Explain in detail what task 1.7 (providers and basic sending) contains and how it will be built, before starting it.

**Answer (plan only):** a new `apps/providers` app (`base.py` with `EmailMessage`, `SendResult`, the `EmailProvider` protocol and `ProviderError` → `Transient`/`PermanentProviderError`; `fake.py`, `console.py`, `smtp.py` on stdlib `smtplib`; `registry.get_provider()` from `EMAIL_PROVIDER`). In `apps/notifications/services.py`: `send_now()` (Phase 1 only: `PENDING → QUEUED`, then `deliver()`) and `deliver(notification_id)` (claim `QUEUED → PROCESSING` with `attempt_count + 1`, render the pinned version, `from_email` or `DEFAULT_FROM_EMAIL`, send outside any transaction, then `SENT` with `provider_message_id` or `FAILED` with `last_error_code`). The view calls `send_now()` after `create_notification()`. Plus the `fake_provider` fixture, email settings, `.env.example`, and tests. No new dependency, no migration, no state-machine change. `NotificationAttempt`, retries, dead letters and SES stay in Phase 4.

**Open:** items 23–26 in §4 (POST status after the send, transient errors in Phase 1, ConsoleProvider + production guard, `SMTP_TIMEOUT_SECONDS`).

**Scan:** no manual changes (nothing newer than this file, `.ruff_cache` included).

**Commands run:** `find`, `ls`, `wc`, `grep`, `sed`, `cat`, `date`. No git commands. Only this file changed.

### 2026-11-26 — Pylance warning: `Import "django_filters" could not be resolved from source`

**Asked:** Help resolving the Pylance warning `reportMissingModuleSource` on `import django_filters` in [apps/notifications/filters.py](../apps/notifications/filters.py).

**Findings (editor only; the code and tests are fine):**
- The VS Code Problems panel had exactly one warning in the whole workspace: this one. `django`, `rest_framework` and the rest resolve.
- django-filter 26.2 is installed in `.venv` (`D:\notifyX\notifyX\.venv\Lib\site-packages\django_filters`, installed 13:06 today). The global Pythons (3.14 and 3.11) have none of the project packages.
- The VS Code workspace folder is `d:\notifyX` (the parent of the repo). The Python Environments extension has `d:\notifyX\notifyX\.venv\Scripts\python.exe` selected for it; the older Python-extension entry still remembers the global `C:\Program Files\Python314\python.exe` as auto-selected.
- "Resolved from source" means Pylance found only the bundled type stubs, not the package. VS Code started at 10:25, before django-filter was installed at 13:06, so Pylance's package list is stale.

**Fix given to the user:** Command Palette, "Python: Restart Language Server"; if the warning stays, "Python: Select Interpreter" and pick the `.venv` interpreter (the status bar should show `.venv`), then "Developer: Reload Window". The assistant changed no editor settings.

**Side finding (told to the user, not changed):** the user settings format Python on save with `ms-python.black-formatter` (88 columns), but the project uses `ruff format` with `line-length = 100`. Saving a file can rewrap it, and the `ruff-format` pre-commit hook then rewrites it back, so a commit can fail with "files were modified by this hook". The Ruff extension is not installed. Offered to set the workspace formatter to Ruff if the user wants.

**Scan:** no manual changes; only `.ruff_cache` entries were newer than this file (16:23 IST).

**Commands run:** `find`, `ls`, `grep`, `sed`, a read-only sqlite query of VS Code's workspace state, `python -c` import checks, the VS Code diagnostics tool, a python edit of this file. No git commands. No other files changed.

### 2026-11-26 — Git and pip commands for committing task 1.6

**Asked:** "give me the git commands" (to commit task 1.6 and its follow-up), then "Also give me the pip install -r requirements.txt too".

**Answer (commands for the user to run; the assistant ran none of them):**
- Install: there is no root `requirements.txt`. The command is `python -m pip install -r requirements/development.txt` in the activated `.venv` (it pulls in `base.txt`; `production.txt` is for servers). `python -m pip` because Smart App Control blocks pip's `.exe` launchers. Expected result: mostly "already satisfied" (django-filter 26.2 was installed during task 1.6).
- Git: `git status`, `git add -A`, `git status` again (confirm `.env`, `.venv/` and `.coverage` are not listed), then `git commit` with a Conventional Commits message (`feat(notifications): ...`). If a pre-commit hook rewrites a file, run `git add -A` and commit again; never `--no-verify`. An optional branch per task (`phase-1/notifications`), as rules.md suggests.

**Checked (no git):** `.git` exists at the repo root; `.gitignore` lists `.env`, `.venv/`, `.coverage` and the tool caches; the pre-commit config runs pre-commit-hooks v6.0.0 and ruff v0.17.6.

**Scan:** no manual changes (16:18 IST). **Commands run:** `find`, `ls`, `cat`, `grep`, `sed`, a python edit of this file. No git commands. No other files changed.

### 2026-11-26 — Task 1.6 follow-up: IST timestamps, JSON depth limit, architecture.md; model explained

**Asked:** Explain the `Notification` model field by field, and `Status`, `Kind`, `Priority` and `TRANSITIONS` (how and when they are used and change). Answers to the three new questions: Q1 (item 20) "IST ma", Q2 (item 21) "yes", Q3 (item 22) "yes".

**Interpretation of Q1 (stated to the user):** all API timestamps in IST. The templates API already returned `+05:30`, so the notification API was switched from UTC back to IST, and a filter time without an offset is now read as IST.

**Created**
- [apps/core/parsers.py](../apps/core/parsers.py): `SafeJSONParser`, `MAX_JSON_DEPTH = 32`.
- Tests: [tests/unit/test_parsers.py](../tests/unit/test_parsers.py), [tests/unit/test_core_serializers.py](../tests/unit/test_core_serializers.py), [tests/api/test_json_limits.py](../tests/api/test_json_limits.py) (both JSON endpoints × depths 33, 16,000, 100,000; plus a context at exactly 32 levels is accepted).

**Modified**
- [apps/core/serializers.py](../apps/core/serializers.py): rewritten from UTC to IST (`api_time_zone()`, `APIDateTimeField`, `APIModelSerializer`).
- [apps/notifications/serializers.py](../apps/notifications/serializers.py), [apps/email_templates/serializers.py](../apps/email_templates/serializers.py): use `APIModelSerializer` (the templates output is unchanged, `+05:30`).
- [apps/notifications/filters.py](../apps/notifications/filters.py): a time without an offset is read in `api_time_zone()`; `UTCDateTimeFilter` renamed `APIDateTimeFilter`.
- [config/settings/base.py](../config/settings/base.py): `DEFAULT_PARSER_CLASSES` is `apps.core.parsers.SafeJSONParser`.
- Tests: [test_notification_api.py](../tests/api/test_notification_api.py) (`test_timestamps_are_ist`, `test_a_time_without_an_offset_is_read_as_ist`, new `test_a_time_with_an_offset_is_respected`); [test_template_api.py](../tests/api/test_template_api.py) (new `test_timestamps_are_ist`).
- [architecture.md](architecture.md): §7 `Notification` table and indexes (item 21), §10 conventions (IST; 32-level limit) and the example response, §12.1 tree, decision D16, the "Last updated" date.

**Probe (a temporary test file, deleted afterwards):** through `POST /api/v1/notifications/`, nesting depths of 500 to 10,000 returned 202 and the detail returned 200; 16,000 and 100,000 returned 500. In a shell, 16,000 levels parsed but `json.dumps` raised `RecursionError`; deeper bodies broke `json.loads`. So catching the parser error alone would not have been enough.

**TDD:** the tests were written first. The unit modules failed at import (`No module named 'apps.core.parsers'`; `cannot import name 'APIDateTimeField'`). The API run gave 8 failed, for the expected reasons: depth 33 got "Invalid input." from the serializer; depth 100,000 got 500; notifications returned `...10:00:00Z`; the naive filter time was read as UTC. After implementing, those 106 tests passed.

**Checks:** full suite **500 passed** (twice); **coverage 100%** (739 statements, 110 branches); per layer: unit 340, api 106, security 52, integration 2. `ruff check`: "All checks passed!"; `ruff format`: "93 files already formatted". `makemigrations --check`: "No changes detected". `manage.py check`: development, test and production all report "no issues".

**Scan:** no manual changes (14:45 IST).

**Commands run:** pytest (including the probe, coverage and per-layer runs), ruff, `manage.py check`/`makemigrations --check`/`shell`, `sed`/python edits. No git commands.

### 2026-11-26 — Phase 1 task 1.6: notifications (`apps/notifications`)

**Asked:**
- 12:27 (Q&A): explain task 1.6 and ask its pending questions. Only the scan field was updated then. Another session had written this file at 12:26 (commit commands for 1.1–1.5); its note was kept.
- Then the user answered "(a)" to Q1–Q4 (§4 items 11, 12, 13, 15) and "yes add the django-filter package" (item 8).

**Installed:** django-filter 26.2. It is the latest release, supports Django 6.0 and Python 3.14, and its only dependency is Django.

**Created**
- `apps/notifications/`: [enums.py](../apps/notifications/enums.py), [services.py](../apps/notifications/services.py), [serializers.py](../apps/notifications/serializers.py), [filters.py](../apps/notifications/filters.py), [views.py](../apps/notifications/views.py), [migrations/0001_create_notification.py](../apps/notifications/migrations/0001_create_notification.py)
- [apps/core/serializers.py](../apps/core/serializers.py)
- Tests:
  - [tests/unit/test_state_machine.py](../tests/unit/test_state_machine.py): its own copy of the architecture §6 table; all 64 pairs; the 15 allowed and 49 forbidden transitions run against PostgreSQL;
  - [test_notification_services.py](../tests/unit/test_notification_services.py), [test_notification_admin.py](../tests/unit/test_notification_admin.py);
  - [tests/api/test_notification_api.py](../tests/api/test_notification_api.py);
  - [tests/integration/test_notification_transitions.py](../tests/integration/test_notification_transitions.py): 8 threads claim one row; exactly one wins.

**Modified**
- [apps/notifications/models.py](../apps/notifications/models.py), [admin.py](../apps/notifications/admin.py), [urls.py](../apps/notifications/urls.py): the stubs replaced.
- [requirements/base.txt](../requirements/base.txt); [config/settings/base.py](../config/settings/base.py) (`django_filters`, `DEFAULT_FILTER_BACKENDS`).
- [tests/conftest.py](../tests/conftest.py): `order_receipt_template`, `notification_payload`. [tests/factories.py](../tests/factories.py): `NotificationFactory`; the docstring now says `NotificationAttempt` is Phase 4. [tests/security/test_api_permissions.py](../tests/security/test_api_permissions.py): 4 notification tests.
- [phases.md](phases.md): 1.6 ticked; the 1.2 fixture line and the Phase 1 status updated.

**TDD**
- Tests were written first. The first run failed at collection for the expected reason: `ImportError: cannot import name 'Notification' from 'apps.notifications.models'`.
- The first run of the new tests after implementing gave 243 passed and 3 failed. The cause was a test-fixture bug: the "plain" templates kept the factory's default `html_body` with `{{ name }}`. The fixtures were fixed.
- **Mutation checks** (the files were backed up in the scratchpad and restored; restoration confirmed):
  - NUL check disabled: the NUL tests got `500`, from `DataError: unsupported Unicode escape sequence`.
  - `transition()` rewritten as read-then-write: the concurrency test failed in 3 of 3 runs. Restored: passed 3 of 3.
- Final: **479 passed** (twice), **coverage 100%** (709 statements, 100 branches). Per layer: unit 328, api 97, security 52, integration 2.

**Checks**
- ruff: `format` reformatted 4 new files, then "89 files already formatted"; `check`: "All checks passed!" (DJ001 accepts the nullable unique `provider_message_id`).
- `makemigrations --check`: "No changes detected" (development and test settings). `manage.py check`: development, test and production all report "no issues".
- The new migration was regenerated once, before it was ever applied, to give `Kind.OTP` the label "OTP" instead of "Otp".

**Found (now §4 items 20–22):** the templates API returns `+05:30` timestamps; a proposed architecture.md wording update; deeply nested JSON makes DRF's parser raise `RecursionError` (a 500).

**Not done:** the dev database was not migrated, and nothing is sent yet (task 1.7).

**Scan:** no manual changes at the start; only `.ruff_cache` files (a tool cache) were newer than this file.

**Commands run:** pip install/freeze, `docker ps`, `makemigrations` (twice, after deleting this request's own unapplied migration), pytest (many runs, including coverage, per-layer and mutation runs), ruff, `manage.py check`/`makemigrations --check`, `manage.py shell` checks (timestamp format; nested-JSON parsing), python edits of phases.md and this file. No git commands.

### 2026-11-26 — Phase 1 task 1.5: email templates (`apps/email_templates`)

**Asked:** The user approved Jinja2 3.1.6, the `email_templates` label, and the two architecture.md wording fixes, then (per the previous turn) task 1.5. On 2026-11-25 there was also a Q&A request: an explanation, with examples, of every task 1.4 file. No changes; only the scan time was updated.

**Environment:** Docker Desktop was stopped again. The assistant relaunched it, and `notifyx-redis-1` came back healthy by itself. `pip install Jinja2==3.1.6` brought MarkupSafe 3.0.4; its C speedups load fine.

**Created**
- `apps/email_templates/`: [apps.py](../apps/email_templates/apps.py), [models.py](../apps/email_templates/models.py), [rendering.py](../apps/email_templates/rendering.py), [services.py](../apps/email_templates/services.py), [serializers.py](../apps/email_templates/serializers.py), [views.py](../apps/email_templates/views.py), [urls.py](../apps/email_templates/urls.py), [admin.py](../apps/email_templates/admin.py), [migrations/0001_create_emailtemplate.py](../apps/email_templates/migrations/0001_create_emailtemplate.py)
- Tests: [tests/unit/test_email_renderer.py](../tests/unit/test_email_renderer.py), [test_template_services.py](../tests/unit/test_template_services.py), [test_template_admin.py](../tests/unit/test_template_admin.py), [tests/api/test_template_api.py](../tests/api/test_template_api.py), [tests/security/test_template_sandbox.py](../tests/security/test_template_sandbox.py) (11 escape payloads × 3 fields), [tests/security/test_api_permissions.py](../tests/security/test_api_permissions.py), [tests/integration/test_template_versions.py](../tests/integration/test_template_versions.py)

**Modified**
- [requirements/base.txt](../requirements/base.txt): Jinja2, MarkupSafe.
- [architecture.md](architecture.md) §7: the `key_prefix` and `from_email` wording (approved item 19).
- [apps/core/exceptions.py](../apps/core/exceptions.py): Django `ValidationError` mapped to `400 validation_error`.
- [config/settings/base.py](../config/settings/base.py): `apps.email_templates` installed.
- [config/urls.py](../config/urls.py): `api/v1/` now includes the template router.
- [tests/factories.py](../tests/factories.py): `EmailTemplateFactory`.
- [tests/unit/test_exceptions.py](../tests/unit/test_exceptions.py): two tests for the Django `ValidationError` mapping.
- [phases.md](phases.md): 1.5 ticked; the Phase 1 status updated.

**Fixed a flaky task 1.4 test:** `test_create_client_stores_only_the_hash` used `raw_key.split("_")[2]`. The URL-safe secret can contain `_`, so it sometimes compared only a short fragment, which could occur inside the hex hash by chance. It now uses `split("_", 2)`, and passed 30 of 30 repeated runs.

**TDD**
- Tests were written first. The first run failed on collection for the expected reason: 7 modules raised `ModuleNotFoundError: apps.email_templates`.
- The first green run gave 235 passed. Coverage then showed 3 untested lines: the syntax-error-at-render branch and the concurrent-duplicate-create branch. Tests were added for both.
- Final: **237 passed** (twice in a row), **coverage 100%** (473 statements, 72 branches).
- **Mutation check of the concurrency test:** without `select_for_update` it failed in 2 of 3 runs with `IntegrityError` (duplicate version 2). With the lock it passed 5 of 5.

**Checks**
- ruff: `format` reformatted 3 files. `check --fix` removed one quoted annotation (UP037; Python 3.14 has lazy annotations). Then "All checks passed!" and "78 files already formatted".
- `manage.py check`: development, test and production all report "no issues". `makemigrations --check`: "No changes detected" under development and under test settings.
- Per layer: unit 154, api 32, security 48, integration 1 (before the two added unit tests).

**Not covered yet:** acceptance criterion 3 at the API level (undefined variable gives 400 at notification create) arrives with 1.6; the renderer already enforces it.

**Scan:** no manual changes (11:04 IST). The "changed on disk" notices during this request came from this request's own `ruff format`/`--fix` and the `sed`/python edits of phases.md and memory.md.

**Commands run:** pip install/freeze, launching Docker Desktop, `docker info`/`compose up -d redis`/`inspect`, `makemigrations email_templates --name create_emailtemplate`, pytest (many runs, including coverage and repeat runs), ruff, `manage.py check`/`makemigrations --check`, `sed`/python for doc edits. No git commands.

### 2026-11-25 — Phase 1 task 1.4: API clients (`apps/clients`); Redis in Docker

**Asked:**
- On 2026-11-20 the user answered "a" to the Redis question. The assistant's first attempt to check Docker was interrupted: the user sent "stop", and the permission request was closed.
- On 2026-11-25 the user said "continue": resume with Redis via Docker, then task 1.4.

**Environment**
- The Docker daemon was not running. The assistant launched Docker Desktop (ready after about 5 s, server 29.8.0) and ran `docker compose up -d redis`.
- `notifyx-redis-1` (`redis:7.4`) is healthy and answers `PONG`. The `.env` file was not read; compose read it itself, and no values were printed.

**Created**
- `apps/clients/`: [apps.py](../apps/clients/apps.py), [models.py](../apps/clients/models.py), [services.py](../apps/clients/services.py), [authentication.py](../apps/clients/authentication.py), [admin.py](../apps/clients/admin.py), [rotated_keys.html](../apps/clients/templates/admin/clients/apiclient/rotated_keys.html), [create_api_client.py](../apps/clients/management/commands/create_api_client.py), [migrations/0001_create_apiclient.py](../apps/clients/migrations/0001_create_apiclient.py)
- `tests/testapp/` `views.py` (`WhoAmIView`) and `urls.py`
- Tests: [tests/unit/test_client_services.py](../tests/unit/test_client_services.py), [test_create_api_client_command.py](../tests/unit/test_create_api_client_command.py), [test_client_admin.py](../tests/unit/test_client_admin.py), [tests/api/test_authentication.py](../tests/api/test_authentication.py)

**Modified**
- [tests/conftest.py](../tests/conftest.py): the `client_app`, `other_client_app` and `auth_client` fixtures.
- [tests/factories.py](../tests/factories.py): `ClientAppFactory`, built through `create_client`, with `.raw_key`.
- [config/settings/base.py](../config/settings/base.py): `apps.clients` installed; `DEFAULT_AUTHENTICATION_CLASSES` is `ApiKeyAuthentication`; `DEFAULT_PERMISSION_CLASSES` is `IsAuthenticated`.
- [phases.md](phases.md): 1.4 ticked; the deferred 1.2 fixture line updated; the Phase 1 status updated.

**TDD**
- Tests were written first. The first run failed for the expected reason: `conftest.py` raised `ModuleNotFoundError: No module named 'apps.clients'`.
- After implementing, **133 passed**. Coverage showed `authentication.py` lines 31–32 (non-ASCII header) untested, so a test case was added. Result: **134 passed, coverage 100%** (285 statements, 46 branches).

**Checks**
- `ruff check .`: passed. `ruff format`: 2 files reformatted (`admin.py`, `create_api_client.py`), then "62 files already formatted".
- `manage.py check`: development, test and production all report "no issues".
- `makemigrations --check`: "No changes detected" under development and under test settings.
- `pytest -m api`: 11 passed with the Redis guard active (12 after the added case).

**Not done:** the dev database was not migrated, and no real client was created. That is left to the user as an optional demo.

**Open:** §4 item 19 (architecture wording) is proposed, not edited.

**Scan:** no manual changes (17:32 IST). The "changed on disk" notices for `admin.py` and `create_api_client.py` were this request's own `ruff format`.

**Commands run:**
- `docker version`/`info`/`compose up -d redis`/`exec redis-cli ping`/`ps`, and launching Docker Desktop;
- `makemigrations clients --name create_apiclient`;
- pytest (several runs, including coverage), ruff, `manage.py check`/`makemigrations --check`.

No git commands.

### 2026-11-20 — Phase 1 task 1.3: core building blocks (`apps/core`)

**Asked:**
- The user asked for an explanation of task 1.3, in two rounds of Q&A. Topics: what 1.3 is (the base before the notifications app, which is 1.6), which files hold the abstract models, the error envelope, cursor pagination vs. page numbers, tenant isolation and 404 vs. 403, and structlog.
- The user proposed their own `validate_email_address()`. It was reviewed:
  - it logged raw addresses (PII);
  - it discarded the normalized value;
  - it lowercased the local part;
  - it had no explicit CR/LF check;
  - the length check came after Django's, which accepts 256 characters (tested);
  - spaces and length shared one error message;
  - its docs said both 254 and 255.
- The user then answered "ha" to the three decisions (`created_at` from the database clock, Phase 1 errors only, safe `X-Request-ID` rule) and to the revised validator.

**Created**
- `apps/core/`: [apps.py](../apps/core/apps.py), [models.py](../apps/core/models.py), [exceptions.py](../apps/core/exceptions.py), [middleware.py](../apps/core/middleware.py), [pagination.py](../apps/core/pagination.py), [viewsets.py](../apps/core/viewsets.py), [validators.py](../apps/core/validators.py), [views.py](../apps/core/views.py)
- `tests/testapp/` (`apps.py`, `models.py`; test-only `Record` model)
- Tests in `tests/unit/`: [test_validators.py](../tests/unit/test_validators.py), [test_exceptions.py](../tests/unit/test_exceptions.py), [test_middleware.py](../tests/unit/test_middleware.py), [test_core_models.py](../tests/unit/test_core_models.py), [test_pagination.py](../tests/unit/test_pagination.py), [test_viewsets.py](../tests/unit/test_viewsets.py)

**Modified**
- [config/settings/base.py](../config/settings/base.py): `rest_framework` and `apps.core` installed; `RequestIDMiddleware` first; `REST_FRAMEWORK` (exception handler, cursor pagination, `PAGE_SIZE` 50, JSON-only renderer and parser).
- [config/settings/test.py](../config/settings/test.py): adds `tests.testapp` to `INSTALLED_APPS`.
- [config/urls.py](../config/urls.py): `handler404`, `handler500`.
- [phases.md](phases.md): 1.3 ticked; Phase 1 status updated.

**TDD:** tests were written first. The first run failed for the expected reason (`ModuleNotFoundError: No module named 'apps.core'`). After implementing: **87 passed**.

**Checks**
- `ruff check .`: passed. `ruff format`: one test file reformatted, then "47 files already formatted".
- `manage.py check`: development, test, and production (`DEBUG=False`, hosts set) all report "no issues".
- `makemigrations --check`: "No changes detected" under development and under test settings.
- Coverage of `apps/`: 100% (141 statements, 24 branches).
- End-to-end with the Django test client and test settings: `GET /api/v1/does-not-exist/` with `X-Request-ID: demo-123` returned `404 application/json`, `X-Request-ID: demo-123` and the envelope. An unsafe ID (`bad id!`) was replaced by a UUID.

**Scan:** no manual changes (13:02 IST). The later "file changed on disk" notice for `test_exceptions.py` was this request's own `ruff format`.

**Commands run:** pytest (several runs, including coverage), ruff, `manage.py check`/`makemigrations --check`, and a Django test-client demo. No git commands.

### 2026-11-20 — Phase 1 task 1.2: test foundation; new rule on `memory.md`

**Asked**
- "start 1.2", taken as approval of the listed test packages.
- Mid-task: "Add one more rule in rules.md: do not take permission to update the memory.md file, while you are in manual mode do not take permission."

**Installed:** pytest 9.2.0, pytest-django 4.14.0, pytest-cov 7.1.0, pytest-mock 3.17.0 and factory-boy 3.3.3. Pulled in: colorama 0.4.6 (Windows only), coverage 7.17.3, Faker 40.54.0, iniconfig 2.3.1, pluggy 1.7.0 and Pygments 2.21.0. `pip install -r requirements/development.txt` exits 0.

**Created**
- [pytest.ini](../pytest.ini)
- `tests/__init__.py` and `__init__.py` in each layer folder
- [tests/conftest.py](../tests/conftest.py), [tests/helpers.py](../tests/helpers.py), [tests/factories.py](../tests/factories.py) (stub)
- [tests/unit/test_helpers.py](../tests/unit/test_helpers.py), [tests/unit/test_test_environment.py](../tests/unit/test_test_environment.py)
- [load_tests/README.md](../load_tests/README.md)

**Modified**
- [config/settings/test.py](../config/settings/test.py): Redis db 10–12 (`TEST_REDIS_URL`), `CELERY_TASK_ALWAYS_EAGER = False`, `EMAIL_PROVIDER = "fake"`, dummy AWS env vars, OTP TTL 5/1 s, and caplog notes.
- [requirements/development.txt](../requirements/development.txt).
- [pyproject.toml](../pyproject.toml): tests also ignore S105/S106.
- [phases.md](phases.md): 1.2 items ticked; the fixtures that need later models are split into an unticked item for 1.4–1.7; the Phase 1 status updated.
- [rules.md](rules.md): rule 12, §2.2 and §2.6 now say the `memory.md` update is pre-approved and permission is never asked, in any mode. A note records that the user deferred the Claude Code allow rule.
- The assistant's own memory note (`update-memory-md`) also records this preference.

**TDD**
- Tests were written first. The first run failed for the expected reason: `ModuleNotFoundError: No module named 'tests.helpers'`.
- After implementing: **22 passed**. That includes the PostgreSQL test-database test: pytest-django created `test_<POSTGRES_DB>` on the native PG 18 using the real `.env`.

**Checks**
- `ruff check .`: first found S105 in a test (`AWS_SECRET_ACCESS_KEY == "testing"`), fixed with the tests ignore. Then "All checks passed!" and "29 files already formatted".
- Markers: `pytest -m unit` gives 22 passed; `-m api` gives 22 deselected.
- `pytest --cov=apps`: 57% of 7 statements; `apps/notifications/urls.py` is not imported by any test yet. This is the baseline.
- `manage.py check` with development and with test settings: "no issues". `makemigrations --check`: "No changes detected". `pre_commit validate-config`: valid.
- Redis guard probe: a temporary `tests/api/test_tmp_guard_probe.py` errored with `TimeoutError: Timeout connecting to server`, because Redis is not running. The file was deleted. See §4 item 10.

**Not done:** the Claude Code settings allow rule for `memory.md`. The `update-config` skill call was rejected by the user ("No not now").

**Scan:** no manual changes (12:33 IST). **Commands run:** pip install/freeze, pytest (several runs), ruff, `manage.py check`/`makemigrations --check`, `pre_commit validate-config`, `mkdir`, and creating/deleting the temporary probe file. No git commands.

### 2026-11-20 — Task 1.1 confirmed by the user; ready to commit

**Asked:** The user pasted `pip list` from `.venv`, then ran `deactivate`, `activate.bat` and `python manage.py check` in a fresh Command Prompt, which printed **"System check identified no issues (0 silenced)"**. The user asked whether they can now commit manually.

**Findings**
- `pip list` matches `requirements/development.txt` exactly (plus pip 26.3).
- The `.venv` `.pth` fix works in the user's own terminal. **Task 1.1 is verified end to end.**
- Pre-commit readiness checks passed:
  - `ruff check .`: "All checks passed!";
  - `ruff format --check .`: "16 files already formatted";
  - `pre_commit validate-config`: valid;
  - `.gitignore` covers `.env`, `.venv/`, `.ruff_cache/` and `.vscode/`.
- Answer: yes, commit. Run `git add -A` again first: `memory.md` changed after the user's earlier `git add -A`.

**Changed:** only this file. **Scan:** no manual changes (12:29 IST). **Commands run:** the scan `find`, `grep` on `.gitignore`, ruff, and `pre_commit validate-config`. No git commands.

### 2026-11-20 — Robust psycopg fix (`.pth` in `.venv`); correction of the previous two entries

**Asked:** In a fresh Command Prompt, `activate.bat` → `where python` showed `.venv` first. But `where libpq.dll` found nothing, and `manage.py check` failed with the psycopg error. The user asked: would it work in Docker?

**Correction:**
- The entry "VS Code terminal PATH fix without a restart" was wrong: `.vscode/settings.json` was placed in `D:\notifyX\notifyX\.vscode\`, but the VS Code workspace root is `D:\notifyX`, so VS Code never read it.
- The entry "Task 1.1 verified in the user's terminal" wrongly credited that file. The earlier passing check most likely came from a cmd started inside a PowerShell session that already had `$env:Path` updated and the venv activated. The file was deleted (it was created by the assistant in this conversation and had no effect).

**Docker answer:**
- Yes: in a Linux container, Smart App Control doesn't apply, and `psycopg-binary` works.
- But Django in Docker needs Docker Desktop running, a Dockerfile and an `api` service (Phase 6 scope, ask-first). Every command would run through `docker compose run`. The container can't use `localhost` for the native PG 18, so it would need the compose postgres (port 5432 clash) or `host.docker.internal`. Debugging is also harder.
- Proposed: stay native now. Workers go to Docker from Phase 2 (rules §12), and the full Docker setup in Phase 6.

**Created:** `.venv\Lib\site-packages\notifyx_libpq.pth` (see §2, local environment). **Deleted:** `.vscode/settings.json` and the empty `.vscode/`.

**Tests (this shell has no PG 18 on `PATH`)**
- `import psycopg`: `impl = python`, libpq 180004.
- `manage.py check` with the real `.env`: "no issues".
- `cmd.exe` with `PATH=C:\Windows\system32;C:\Windows` running `.venv\Scripts\python.exe manage.py check`: "no issues".
- The same with `activate.bat` and then `python manage.py check`: "no issues".
- System Python is unaffected (`PSYCOPG_IMPL` not set).

**Scan:** no manual changes (12:26 IST). **Commands run:** the scan `find`, `sysconfig` lookup, the tests above, and `rm`/`rmdir` of `.vscode`. No git commands.

### 2026-11-20 — Task 1.1 verified in the user's terminal

**Asked:** In a new **Command Prompt** (cmd) terminal, the user ran `.venv\Scripts\Activate.ps1`, `$env:Path -split ';' | Select-String PostgreSQL` and `python manage.py check`. The second command errored with "The filename, directory name, or volume label syntax is incorrect". `manage.py check` printed **"System check identified no issues (0 silenced)"**.

**Findings**
- The error came from running PowerShell syntax (`$env:Path`, `Select-String`, `Activate.ps1`) in cmd. It is not a project problem.
- System Python has Django but **no psycopg**, so the passing check must have used `.venv`'s Python with PG 18's `libpq.dll` on `PATH`. The `.vscode/settings.json` fix works in a new terminal without restarting VS Code.
- **Task 1.1 is fully verified with the real `.env` in the user's own terminal.**
- The cmd equivalents were given: `.venv\Scripts\activate.bat`, `where python`, `where libpq.dll`.

**Changed:** only this file. **Scan:** no manual changes.

**Commands run:** system-Python package check (`pip list`, filtered) and a psycopg import test; the scan `find`. No git commands.

### 2026-11-20 — VS Code terminal PATH fix without a restart

**Asked:** A new terminal still failed with the psycopg error ("Bhai aa jovo ne issue aave che"). Then: should the virtualenv be deleted and recreated?

**Findings**
- The `Code.exe` processes still date from 10:18:11 (checked 12:21), so VS Code was again not fully restarted. No PowerShell profile files exist that could reset `PATH`.
- Recreating `.venv` would **not** help:
  - Smart App Control would block the newly downloaded `psycopg-binary` DLL the same way;
  - the missing piece is `libpq.dll` on the terminal's `PATH`, which a virtualenv doesn't control.

  So `.venv` was kept.

**Created**
- `.vscode/settings.json`: local only, because `.vscode/` is gitignored. It sets `terminal.integrated.env.windows.PATH` to `${env:PATH};C:\Program Files\PostgreSQL\18\bin`, so every new terminal in this workspace gets PG 18's `libpq.dll` without a VS Code restart. After a real restart, the entry may appear twice in `PATH`, which is harmless.

**Scan:** no manual changes. **Commands run:** `Get-Process` start times, a PowerShell profile existence check, `ls`/`grep` on `.vscode` and `.gitignore`. No git commands.

### 2026-11-20 — `manage.py check` passes for the user; new terminals still lack the PATH

**Asked:** In a new terminal, `python manage.py check` still failed with the psycopg error. After `$env:Path += ";C:\Program Files\PostgreSQL\18\bin"` it printed "System check identified no issues (0 silenced)". The user asked why the error remains.

**Findings**
- **Task 1.1's check now passes in the user's own terminal**, with the real `.env`.
- The user `Path` correctly contains `C:\Program Files\PostgreSQL\18\bin` (REG_SZ).
- All 24 `Code.exe` processes started at 10:18:11–10:18:42, before the PATH change (about 12:10). VS Code was never fully restarted, so every new integrated terminal inherits its old environment. A "Reload Window" or a new terminal does not refresh it.
- This assistant's shell (a child of VS Code) also lacks PG 18 on `PATH`, which confirms it.
- Fix given:
  - quit VS Code fully (File → Exit, with no `Code.exe` left in Task Manager);
  - reopen it from the Start menu or taskbar, not from an old terminal;
  - restarting VS Code also ends this Claude Code session; it can be resumed.

**Changed:** only this file. **Scan:** no manual changes.

**Commands run:** `reg query` (Path type and the PostgreSQL entry only), `Get-Process Code` start times, and a `PATH` check of this shell. No git commands.

### 2026-11-20 — pre-commit passes on the new code; psycopg still failing in the user's open terminal

**Asked:** The user pasted the output of these commands and asked for a fix for the psycopg error:
- `git status`, `git add -A` and `python -m pre_commit run --all-files`;
- the user-`PATH` commands, then `python manage.py check` in the same terminal.

**Findings**
- With the restructure staged, **all nine hooks passed, none skipped**: trailing whitespace, end of files, yaml, toml, merge conflicts, large files, private key, ruff check and ruff format. pre-commit for task 1.1 is now verified on the real files.
- `git status` (run before `git add`) listed the expected changes:
  - modified `.gitignore`, `memory.md`, `phases.md` and `testing-strategy.md`;
  - the old `notifyX/...` files deleted;
  - new untracked files at the root.

  `.env` and `.venv` did not appear, so the gitignore works.
- The git "LF will be replaced by CRLF" warnings come from the user's `core.autocrlf` setting. The files were written with LF. The repository stores LF and the working copy gets CRLF, which is harmless.
- `manage.py check` still failed with "Error loading psycopg module" and "libpq library not found". The cause is that `[Environment]::SetEnvironmentVariable(..., "User")` only updates the registry: it is saved (confirmed with `reg query`), but processes that are already running, including that terminal, keep their old `PATH`.
- Fix given: restart VS Code completely, or in the open terminal run `$env:Path += ";C:\Program Files\PostgreSQL\18\bin"`.

**Changed:** only this file.

**Scan:** no manual changes (12:14 IST). Staging with `git add -A` was the user's own git action; no files changed.

**Commands run:** `reg query HKCU\Environment` (presence check only) and the scan `find`. No git commands.

### 2026-11-20 — Review of the user's pre-commit log

**Asked:** The user pasted logs from:
- `python -m pre_commit install` and `run --all-files`;
- `python -m pip install -r requirements/development.txt`;
- `python -m pip install --upgrade pip`.

**Findings**
- `pre-commit install` succeeded (`.git\hooks\pre-commit`), and both hook environments installed. The `python -m` entries work under Smart App Control.
- The `run --all-files` result is **not yet a real check of the new code**. `check yaml`, `check toml` and `ruff check` were "(no files to check) Skipped". pre-commit only sees files that git tracks, and the restructured files are not staged yet. The checks that passed covered the tracked files that still exist: `.gitignore` and `documentation/*.md`. `ruff-format` ran because ruff-pre-commit v0.17.6 includes `markdown` in its `types_or`, but `documentation` is excluded in `pyproject.toml`.
- The requirements install reported everything "already satisfied". pip in `.venv` was upgraded by the user from 26.1.1 to 26.3. pip is not a project dependency, so no requirements change is needed. The "Cache entry deserialization failed" warnings are harmless.
- `.env` now exists at the root (1,697 bytes; contents not read). `python manage.py check` with it passes ("System check identified no issues"), but only when PG 18 `bin` is on `PATH`. The user's saved user `Path` does **not** contain PG 18 `bin` yet, so the check fails in their own terminal until the PATH fix is applied.

**Changed:** only this file.

**Scan:** no manual changes in tracked paths. `.env` was created by the user; the scan excludes it, and it was checked by name and size only.

**Commands run:**
- `curl` of ruff-pre-commit's `.pre-commit-hooks.yaml`;
- `reg query HKCU\Environment` (Path; only whether PG 18 `bin` is present);
- `ls -l .env` (size only);
- `manage.py check` with PG 18 `bin` on this shell's `PATH`;
- the scan `find`.

No git commands.

### 2026-11-20 — Fix errors after task 1.1 (`SECRET_KEY` missing, `pre-commit.exe` blocked)

**Asked:** The user reported three errors and asked for exact commands:
- `python manage.py check` raised `UndefinedValueError: SECRET_KEY not found`;
- `pre-commit install` failed with "An Application Control policy has blocked this file";
- `python pip install -r requirements.txt` failed (wrong command, and that file no longer exists).

The user said they had deleted the old `.env` instead of moving it, and recreated it.

**Findings**
- No `.env` exists anywhere under `D:\notifyX` (checked by file name only; no contents read). The recreated file was never saved there, so decouple finds no `SECRET_KEY`.
- Smart App Control blocks pip-generated `.exe` launchers. `pre-commit.exe` and `django-admin.exe` exit 126; `ruff.exe` and `python -m pre_commit` work.
- A simulated hook environment (virtualenv plus the pre-commit-hooks 6.0.0 wheel) showed that `check-toml.exe` is blocked (126), while `python -m pre_commit_hooks.check_toml`, `check_yaml` and `detect_private_key` pass. The wheel confirmed that all seven hook modules have a `__main__` guard.
- psycopg also works with PG 18 `bin` **appended** to `PATH` (pure-Python implementation).
- The third command should be `python -m pip install -r requirements/development.txt`. It wasn't needed: the packages are already installed.

**Changed**
- [.pre-commit-config.yaml](../.pre-commit-config.yaml): every pre-commit-hooks hook now overrides `entry` with `python -m pre_commit_hooks.<module>`. The header documents `python -m pre_commit install` / `run`, with the reason. The ruff hooks are unchanged. `python -m pre_commit validate-config` exits 0.

**Manual change (detected by scan):** the user deleted `notifyX/.env` and the `notifyX/` folder (snapshot comparison). No other manual changes; the only file newer than `memory.md` was this request's `.pre-commit-config.yaml`.

**Commands run:**
- `find`, `ls` and `file` on names and encodings only (`.env.example` is ASCII; no `.env` exists);
- `--version` runs of the launchers;
- `pip download pre-commit-hooks==6.0.0` into the scratchpad, inspected as a zip;
- a scratchpad virtualenv to test the hook modules (deleted afterwards);
- `pre_commit validate-config`.

No git commands, no `pre-commit install` (the user runs it), and no `.env` contents read.

### 2026-11-20 — Phase 1 task 1.1: restructure the scaffold

**Asked:** Restructure the scaffold (task 1.1):
- move the project to the repository root and rename `notifyX/notifyX/` to `config/`;
- split settings into base, development, test and production, keeping the production checks;
- move the app to `apps/notifications/` and remove the placeholder view and `app_name = "myapp"`;
- split and pin the requirements;
- add `pyproject.toml`, `docker-compose.yml` (postgres, redis, mailpit) and the pre-commit config.

Check: `manage.py check` passes under each settings module.

Before that, in this conversation, there were two question-only requests: why the restructure is needed, and why there are four settings files, what `DJANGO_SETTINGS_MODULE` does and the file-by-file 1.1 plan. The user asked for no file edits during those, so `memory.md` was not touched then. The user then answered the five open decisions recorded in §3.

**Moved**
- `notifyX/manage.py` → [manage.py](../manage.py)
- `notifyX/.env.example` → [.env.example](../.env.example)
- `notifyX/notifyX/{__init__,urls,wsgi,asgi}.py` → [config/](../config/)
- `notifyX/notifyX/settings.py` → [config/settings/base.py](../config/settings/base.py), then split
- `notifyX/notifications/{__init__,admin,apps,models,urls}.py`, `migrations/__init__.py` → [apps/notifications/](../apps/notifications/)
- `notifyX/requirements.txt` → [requirements/base.txt](../requirements/base.txt)

**Created**
- [config/settings/development.py](../config/settings/development.py), [test.py](../config/settings/test.py), [production.py](../config/settings/production.py), `config/settings/__init__.py`, `apps/__init__.py`
- [requirements/development.txt](../requirements/development.txt), [requirements/production.txt](../requirements/production.txt)
- [pyproject.toml](../pyproject.toml), [.pre-commit-config.yaml](../.pre-commit-config.yaml), [docker-compose.yml](../docker-compose.yml)
- `.venv/` (Python 3.14.5) with `requirements/development.txt` installed

**Modified**
- `base.py`:
  - `BASE_DIR` is now the repository root; `ROOT_URLCONF` is `config.urls` and `WSGI_APPLICATION` is `config.wsgi.application`;
  - the app is `apps.notifications`;
  - `DJANGO_ENV` and its validation are removed; the production checks and security block moved to `production.py`.
- `production.py`: `ALLOWED_HOSTS` is read with no default (decision in §3).
- `manage.py`: default settings `config.settings.development`. `config/wsgi.py` and `config/asgi.py`: default `config.settings.production`.
- `config/urls.py`: now includes `apps.notifications.urls`.
- `apps/notifications/apps.py`: `name = "apps.notifications"`, `label = "notifications"`.
- `apps/notifications/urls.py`: `app_name = "notifications"`, empty `urlpatterns`.
- `models.py` and `admin.py`: the unused-import stubs are replaced by docstrings, so ruff passes.
- `requirements/base.txt`: `channels` removed; `psycopg[binary]==3.3.9` and `python-decouple==3.8` pinned. `development.txt` also pins pre-commit's own dependencies.
- `.env.example`: `DJANGO_ENV` removed, with notes on `DJANGO_SETTINGS_MODULE`, `ALLOWED_HOSTS` and `POSTGRES_PORT`.
- `.gitignore`: tool caches and coverage output added.
- [phases.md](phases.md): task 1.1 ticked; Phase 1 set to 🟨 In progress.
- [testing-strategy.md](testing-strategy.md): reformatted by mistake by `ruff format .`. Long lines in Python code samples were wrapped; the meaning is unchanged. Ruff now excludes `documentation/`. See §4 item 18.

**Deleted (user approved):**
- `notifyX/venv/`;
- `notifyX/notifications/views.py` (placeholder view) and `tests.py` (empty `TestCase` stub);
- the old `notifyX/notifyX/` and `notifyX/notifications/` folders.

Only `notifyX/.env` remains, for the user to move.

**Checks run.** `.env` is still in `notifyX/`, so these used dummy, non-secret env values. `PATH` included PG 18's `bin`, because of the psycopg DLL block (§4 item 16).
- `python manage.py check`: default (development), `--settings=config.settings.development`, `config.settings.test`, and `config.settings.production` with `DEBUG=False` and hosts set. All four report "System check identified no issues (0 silenced)".
- Production with `DEBUG=True`: fails with `ImproperlyConfigured: DEBUG must be False in production.` (expected).
- Production with no `ALLOWED_HOSTS`: fails with `ImproperlyConfigured: ALLOWED_HOSTS must be configured in production.` (expected).
- `config.wsgi` loads `config.settings.production` by default. The app config is `apps.notifications` with label `notifications`. URL namespaces are `admin` and `notifications`.
- `makemigrations --check --dry-run`: "No changes detected". Its DB consistency check warned, because the dummy credentials can't log in to PostgreSQL.
- `ruff check .`: "All checks passed!". `ruff format --check .`: "16 files already formatted".
- `docker compose config --quiet`: exit 0. No containers were started.
- Without PG 18 on `PATH`, every Django check failed with "Error loading psycopg2 or psycopg module". The cause is a Smart App Control DLL block (state 1 = enforce).

**Not run:** `pre-commit install` / `run` (the user will run them); pytest (no suite until task 1.2); `docker compose up`.

**Scan:** no manual changes at the start (11:35 IST). The only unexpected hit later, `testing-strategy.md`, was caused by this request's `ruff format .`; it is not a manual change.

**Commands run:** `find`, `stat`, `ls`, `mv`, `mkdir`, `touch`, `rm -rf` (approved paths only), `python -m venv`, `pip install`/`freeze`, `ruff`, `manage.py check`/`makemigrations --check`, `docker compose config --quiet`, `reg query` (Smart App Control state), `curl` (release tags for pre-commit-hooks, ruff-pre-commit and mailpit). No git commands.

### 2026-11-20 — Project memory file and update rule

**Asked:** Create `documentation/memory.md`, to be updated after every piece of work. Add a rule to `rules.md`: update it after each request, and scan the repository for manual changes not yet recorded.

**Changes**
- Created [memory.md](memory.md) (this file), with the earlier history filled in below.
- [rules.md](rules.md):
  - new §2.6 "Project memory" (update after every request; scan procedure without git; content rules);
  - golden rule 12;
  - working protocol now reads `memory.md` and scans first, and updates `memory.md` last;
  - header date and related docs.
- [phases.md](phases.md): the definition of done now requires `memory.md` to be updated.
- [architecture.md](architecture.md): `memory.md` added to the §12.1 folder tree.

**Scan:** first scan; this establishes the baseline (file list in §2).
- **Manual change (detected by scan):** `notifyX/notifyX/urls.py` (modified 2026-11-19 12:02). The notifications route changed from `api/notifications/` to `api/v1/notifications/`, completing part of restructure step 4.

**Commands run:** file listing with modification times (`find … -printf`) and `date`. No git commands. No tests, as there is no code yet.

### 2026-11-19 — Testing strategy

**Asked:** Update the testing information in every doc to match the user's pytest-based testing recommendation.

**Changes**
- Created [testing-strategy.md](testing-strategy.md):
  - toolkit, test layers and folder layout;
  - `pytest.ini`, test settings and fixtures;
  - unit, API, integration, Celery, reliability, security and load testing;
  - commands, CI skeleton, quality targets, phase plan and TDD.
- [rules.md](rules.md):
  - §10 rewritten; TDD added to the working protocol; testing tools approved;
  - avoid list now includes eager Celery, `manage.py test` / `TestCase` classes, and fakeredis / time-machine;
  - requirements files renamed `base` / `development` / `production`; Ruff `S` rules enabled.
- [phases.md](phases.md):
  - a testing focus and the test files to write for each phase;
  - new Phase 1 task 1.2 "Test foundation"; Phase 2 Celery test setup; Phase 4 accepted-then-timeout scenario;
  - Phase 6 baseline load scenario, CPU/memory measurement and the 7-step CI;
  - coverage targets of 80% overall and 90% for OTP.
- [prd.md](prd.md): FR-9.4 and FR-9.5; §8.5 with NFR-Q1–Q5; baseline and resource-usage metrics; a testing risk.
- [architecture.md](architecture.md):
  - testing tools in the stack;
  - folder tree updated (`documentation/`, `pytest.ini`, `tests/` layers, `load_tests/`, `settings/test.py`);
  - test Redis databases 10–12; `TEST_REDIS_URL` and `E2E_BASE_URL`; decision D15.
- `NotifyX_Project_Overview.md` deliberately left unchanged.

**Manual change (detected during this request):** before this request, the user had moved the overview and the four planning docs from the repository root into `documentation/`.

### 2026-11-19 — Git rule

**Asked:** Add the rule "Do not use git commands; run one only with permission, for that specific request."

**Changes**
- [rules.md](rules.md):
  - new §2.5 "Git commands" and golden rule 11;
  - the §2.4 "Never" list now forbids git commands; the git row removed from "Ask first";
  - §11 commit conventions marked as the user's own.

### 2026-11-19 — Initial planning documents

**Asked:** Analyze `NotifyX_Project_Overview.md` and create `prd.md`, `architecture.md`, `rules.md` and `phases.md`.

**Changes**
- Created [prd.md](prd.md), [architecture.md](architecture.md), [rules.md](rules.md) and [phases.md](phases.md) at the repository root; the user later moved them to `documentation/`.
- Main design proposals:
  - restructure into `config/` + `apps/`, with an `email_templates` app;
  - transactional outbox with an `on_commit` fast path and a `SKIP LOCKED` relay;
  - HMAC + Fernet OTP design;
  - database-backed dead-letter store;
  - SES message tags for webhook correlation;
  - Celery workers run in Docker on Windows.

**Repository state found:** Django scaffold under `notifyX/notifyX/` (single `settings.py`, stub `notifications` app), `requirements.txt` produced by `pip freeze`, Python 3.14.5 virtualenv.
