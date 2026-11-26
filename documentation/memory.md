# NotifyX — Project Memory

| | |
|---|---|
| **Purpose** | Living record of NotifyX's current state, decisions and work history |
| **Last updated** | 2026-11-26 |
| **Last repository scan** | 2026-11-26 16:18 IST (git and pip commands given to the user; no manual changes) |
| **Update rule** | After every request: [rules.md §2.6](rules.md#26-project-memory-documentationmemorymd) |
| **Related docs** | [prd.md](prd.md) · [architecture.md](architecture.md) · [rules.md](rules.md) · [phases.md](phases.md) · [testing-strategy.md](testing-strategy.md) · [NotifyX_Project_Overview.md](NotifyX_Project_Overview.md) |

> This file is written **last** in every request. Its modification time is the baseline for the next manual-change scan.

---

## 1. Current status

| Item | State |
|---|---|
| Stage | Implementation started |
| Active phase | Phase 1, Core notification service. Tasks 1.1–1.6 ✅ done (restructure, test foundation, core building blocks, API clients, email templates, notifications); next is task 1.7 (providers and basic sending) |
| Phase progress | Phase 1 🟨 In progress; phases 2–6 ⬜ Not started ([phases.md](phases.md#progress)) |
| Code | `config/` + `apps/` layout. `apps/core` provides the shared base. `apps/clients` has the `APIClient` model, API-key authentication (the DRF default, with `IsAuthenticated`), the `create_api_client` command and the admin. `apps/email_templates` has versioned `EmailTemplate` rows, sandboxed rendering and `/api/v1/templates/`. `apps/notifications` has the `Notification` model, the state machine (`enums.py`, `services.transition()`), `create_notification()` and `/api/v1/notifications/` (POST 202, GET list with filters, GET detail). Nothing is sent yet (1.7) |
| Tests | 500 passing (unit 340, api 106, security 52, integration 2); coverage of `apps/` is 100% (739 statements, 110 branches). Run with `python -m pytest`, because `pytest.exe` is blocked by Smart App Control. API tests need Redis: `docker compose up -d redis` |
| CI | Not set up (Phase 6) |
| Waiting on the user | Commit task 1.6 and its follow-up (and 1.1–1.5 if not yet committed), with the user's own git. Nothing else is open for 1.6 |

## 2. Repository snapshot

As of the scan on 2026-11-20 11:51 IST, after task 1.1 (excluding `.git/`, `.venv/`, `__pycache__/`, `.ruff_cache/`).

```text
notifyX/                              # repository root (contains .git)
├── .env.example                      # DJANGO_ENV removed; DJANGO_SETTINGS_MODULE explained
├── .gitignore                        # + .ruff_cache/, .pytest_cache/, .coverage, htmlcov/
├── .pre-commit-config.yaml           # pre-commit-hooks v6.0.0 + ruff-pre-commit v0.17.6
├── .venv/                            # Python 3.14.5 virtualenv (gitignored)
├── docker-compose.yml                # postgres:17, redis:7.4, axllent/mailpit:v1.33.1
├── manage.py                         # default config.settings.development
├── pytest.ini                        # config.settings.test, strict markers, layer markers
├── pyproject.toml                    # ruff (line 100, S rules, docs excluded; tests ignore S101/S105/S106) + coverage
├── documentation/
│   ├── NotifyX_Project_Overview.md   # source overview (read-only)
│   ├── prd.md
│   ├── architecture.md
│   ├── rules.md
│   ├── phases.md
│   ├── testing-strategy.md
│   └── memory.md                     # this file
├── requirements/
│   ├── base.txt                      # runtime, exact pins, no channels; + Jinja2 3.1.6, MarkupSafe 3.0.4 (task 1.5); + django-filter 26.2 (task 1.6)
│   ├── development.txt               # -r base + ruff, pre-commit, pytest, pytest-django, pytest-cov, pytest-mock, factory-boy (+ pinned deps)
│   └── production.txt                # -r base (gunicorn in Phase 6)
├── config/
│   ├── __init__.py
│   ├── urls.py                       # admin/, api/v1/notifications/, api/v1/ → email_templates router (templates/); handler404/handler500
│   ├── wsgi.py · asgi.py             # default config.settings.production
│   └── settings/
│       ├── __init__.py
│       ├── base.py                   # shared; reads env via decouple; rest_framework, django_filters + apps.*; REST_FRAMEWORK (JSON only, handler, pagination, DjangoFilterBackend); RequestIDMiddleware first
│       ├── development.py            # DEBUG default True
│       ├── test.py                   # MD5 hasher, Redis db 10–12, never-eager Celery, fake provider, dummy AWS env, OTP TTL 5 s
│       └── production.py             # existing DEBUG/ALLOWED_HOSTS checks + security block
├── apps/
│   ├── __init__.py
│   ├── email_templates/              # task 1.5; label email_templates (D11)
│   │   ├── models.py                 # EmailTemplate (+ EmailTemplateQuerySet.latest_active); unique (api_client, name, version) nulls_distinct=False; body + version>=1 checks
│   │   ├── rendering.py              # ImmutableSandboxedEnvironment x2 (HTML autoescape / text), StrictUndefined; validate_template, render_email, RenderedEmail
│   │   ├── services.py               # create_template, create_version (row lock, then max+1), resolve
│   │   ├── serializers.py · views.py (EmailTemplateViewSet) · urls.py (SimpleRouter) · admin.py (view-only)
│   │   └── migrations/0001_create_emailtemplate.py
│   ├── clients/                      # task 1.4; label clients
│   │   ├── models.py                 # APIClient (name unique, key_prefix idx, key_hash, from_email "", is_active, last_used_at)
│   │   ├── services.py               # generate_api_key, hash_api_key, create_client, get_client_for_key, rotate_key, deactivate, touch_last_used
│   │   ├── authentication.py         # ApiKeyAuthentication ("Authorization: Api-Key nx_<8hex>_<43>")
│   │   ├── admin.py                  # no add/delete; deactivate + rotate actions (keys shown once, no-store)
│   │   ├── templates/admin/clients/apiclient/rotated_keys.html
│   │   ├── management/commands/create_api_client.py
│   │   └── migrations/0001_create_apiclient.py
│   ├── core/                         # task 1.3; label core; no tables
│   │   ├── apps.py · models.py (UUIDModel, TimeStampedModel)
│   │   ├── exceptions.py             # NotifyXError, NotFound, TemplateError, ServiceUnavailable, InvalidTransition, exception_handler
│   │   ├── middleware.py             # RequestIDMiddleware (X-Request-ID)
│   │   ├── pagination.py             # DefaultCursorPagination (-created_at, 50, max 200)
│   │   ├── viewsets.py               # ClientScopedViewSet (client_field="api_client")
│   │   ├── validators.py             # validate_recipient(), MAX_EMAIL_LENGTH = 254
│   │   ├── serializers.py            # api_time_zone(), APIDateTimeField, APIModelSerializer (API timestamps in IST, +05:30)
│   │   ├── parsers.py                # SafeJSONParser: DRF JSONParser + 32-level nesting limit (deep JSON was a 500)
│   │   └── views.py                  # not_found / server_error (JSON envelope)
│   └── notifications/                # task 1.6; name apps.notifications, label notifications
│       ├── enums.py                  # Status (8), Kind, Priority; TRANSITIONS table; can_transition()
│       ├── models.py                 # Notification (Phase 1 columns; 5 indexes; status/kind/priority checks; PROTECT FKs)
│       ├── services.py               # create_notification(), transition() (conditional UPDATE, DB-clock timestamps)
│       ├── serializers.py            # create input (32 KB / no-NUL context), 202 shape, detail/list shape (no context)
│       ├── filters.py                # status, kind, recipient, created_after (>=), created_before (<); naive time = UTC
│       ├── views.py (NotificationViewSet) · urls.py (SimpleRouter, empty prefix) · admin.py (view-only)
│       └── migrations/0001_create_notification.py
├── tests/
│   ├── __init__.py
│   ├── conftest.py                   # layer markers, e2e skip, autouse Redis guard, api_client, client fixtures, order_receipt_template, notification_payload
│   ├── helpers.py                    # layer_of, assert_test_redis_db, flush_test_redis
│   ├── factories.py                  # ClientAppFactory, EmailTemplateFactory, NotificationFactory
│   ├── testapp/                      # test-only app (Record model, /whoami/ view + urls; no migrations), installed only by test settings
│   ├── unit/                         # helpers, test env, validators, exceptions, middleware, core models, pagination, viewsets, client services/command/admin, email renderer, template services/admin, state machine, notification services/admin, parsers, core serializers
│   ├── api/                          # test_authentication.py, test_template_api.py, test_notification_api.py, test_json_limits.py (Redis guard active)
│   ├── security/                     # test_template_sandbox.py, test_api_permissions.py (cross-tenant 404s: templates and notifications)
│   ├── integration/                  # test_template_versions.py (concurrent PUTs), test_notification_transitions.py (8 concurrent claims, one wins); transaction=True
│   └── integration/ · security/ · reliability/ · e2e/   # __init__.py only
├── load_tests/README.md              # Locust arrives in Phase 6
└── .env                              # created by the user from .env.example (gitignored; never read)
```

The old `notifyX/` project folder no longer exists (the user deleted it, with the old `.env`, on 2026-11-20).

**Progress toward the target layout** ([architecture.md §12.2](architecture.md#122-current-state--target)):

| Step | State |
|---|---|
| 1. Move the project to the repo root; `.venv/` at root | ✅ (`.env` still to be moved by the user) |
| 2. Rename `notifyX/notifyX/` → `config/` | ✅ |
| 3. Split settings into `base` / `development` / `test` / `production` | ✅ `DJANGO_ENV` replaced by `DJANGO_SETTINGS_MODULE` |
| 4. Move the app to `apps/notifications/`; `/api/v1/notifications/` route | ✅ Stub view and `app_name = "myapp"` removed; namespace `notifications`, no routes yet |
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
- Redis is not running, and Mailpit is not available.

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

## 4. Open questions and pending confirmations

**Proposed in the planning docs, not yet explicitly confirmed by the user:**

1. ~~Restructure the scaffold to the target layout (architecture.md §12.2) as Phase 1 task 1.1.~~ Approved and done 2026-11-20.
2. ~~`requirements.txt` changes: remove `channels`, pin `psycopg` and `python-decouple`, split into `base` / `development` / `production`.~~ Approved and done 2026-11-20.
3. ~~App label `email_templates` instead of the overview's `templates` (D11).~~ Confirmed by the user 2026-11-26.
4. OTP protection design: HMAC hash for verification plus a Fernet-encrypted delivery copy in Redis; broker messages carry IDs only (D6).
5. Additions beyond the overview: `DeadLetter` model (D8), `Idempotency-Key` header (FR-2.3), SES `notification_id` tag (D12).
6. Whether to add testing notes to `NotifyX_Project_Overview.md`. It was left untouched because rules.md treats it as read-only.
7. Whether to add a `CLAUDE.md` that points AI assistants to `rules.md`, `memory.md` and `phases.md`.

**Raised 2026-11-20 in the Phase 1 notification plan, awaiting the user:**

8. Dependencies for Phase 1 (ask-first, rules §2.3). Versions from the dry run:
   - **Runtime:** Jinja2 3.1.6 approved and installed 2026-11-26 (with MarkupSafe 3.0.4). django-filter 26.2 approved and installed 2026-11-26 (task 1.6). drf-spectacular 0.30.0 (1.8) *still pending*.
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

The user asked (2026-11-20) for an explanation of the notification model and an implementation plan, and will approve before implementation starts.

**Product open questions:** see [prd.md §13](prd.md#13-open-questions) (third queue, retention, cloud target, suppression list, List-Unsubscribe).

## 5. Next steps

1. The user commits task 1.6 and its follow-up (and 1.1–1.5 if not yet committed) with their own git: `git add -A`, then `git commit`.
2. Task 1.7: providers (`EmailProvider`, `ConsoleProvider`, `SMTPProvider`, `FakeProvider`, `registry.get_provider()`), the `fake_provider` fixture, and a synchronous `deliver()` that walks `PENDING → QUEUED → PROCESSING → SENT`/`FAILED` through `transition()` (item 12).
3. Then 1.8 (drf-spectacular; dependency approval still pending).

## 6. Work log

Newest first. Changes found by the repository scan are marked **Manual change (detected by scan)**.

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
