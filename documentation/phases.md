# NotifyX — Delivery Phases

| | |
|---|---|
| **Last updated** | 2026-12-04 |
| **Related docs** | [prd.md](prd.md) · [architecture.md](architecture.md) · [rules.md](rules.md) · [testing-strategy.md](testing-strategy.md) |

The six phases follow the milestones in [NotifyX_Project_Overview.md](NotifyX_Project_Overview.md) §4. Phases are built **in order**. The overview's advice applies: understand how a notification is created, stored and tracked *before* adding Redis and Celery.

## Progress

| Phase | Theme | Week | Testing focus | Status |
|---|---|---|---|---|
| [1](#phase-1--core-notification-service) | Core notification service | 1 | Unit + API | ✅ Done (2026-12-04) |
| [2](#phase-2--asynchronous-processing) | Asynchronous processing | 2 | Unit + integration | ⬜ Not started |
| [3](#phase-3--secure-otp-service) | Secure OTP service | 3 | Unit + API + security | ⬜ Not started |
| [4](#phase-4--reliability-and-fault-tolerance) | Reliability and fault tolerance | 4 | Integration + failure injection | ⬜ Not started |
| [5](#phase-5--monitoring-and-tracking) | Monitoring and tracking | 5 | API + webhook + integration | ⬜ Not started |
| [6](#phase-6--production-readiness) | Production readiness | 6 | Full regression + e2e + load + CI/CD | ⬜ Not started |

Status values: ⬜ Not started · 🟨 In progress · ✅ Done.

## Definition of done (every phase)

A phase is done only when **all** of these hold:

- [ ] Every task checkbox in the phase is ticked.
- [ ] Every acceptance criterion is demonstrated (command or test named next to it).
- [ ] New behavior was built test-first ([testing-strategy.md §19](testing-strategy.md#19-test-driven-development)); every test listed under the phase's **Tests** heading exists and passes.
- [ ] The **full** regression suite (`pytest`) passes, not just the new tests; `ruff check .` and `ruff format --check .` are clean; `makemigrations --check` reports no changes.
- [ ] Coverage (`pytest --cov=apps --cov-report=term-missing`) did not drop. From Phase 6 it is gated at ≥ 80% overall and ≥ 90% for `apps/otp/`.
- [ ] New settings are in `.env.example` and in [architecture.md §13](architecture.md#13-configuration).
- [ ] Any deviation from [architecture.md](architecture.md) has been agreed and written back into the doc.
- [ ] No secrets committed; no OTPs or API keys in logs.
- [ ] Phase status in the table above is updated.
- [ ] [memory.md](memory.md) is updated: status, repository snapshot and work log ([rules.md §2.6](rules.md#26-project-memory-documentationmemorymd)).

---

## Phase 1 — Core notification service

**Goal:** Foundation. Create, store, render, send and track a notification **synchronously**, with clean structure, tenant isolation and tests.
**Week:** 1 · **PRD:** FR-1.1–1.5, 1.7, FR-2.1–2.2, 2.4–2.6, FR-3.1–3.5, FR-6.6 (SMTP, fake), FR-9.1 (generated)
**Testing focus:** Unit + API

### Tasks

**1.1 Restructure the scaffold** (see [architecture.md §12.2](architecture.md#122-current-state--target))
- [x] Move the Django project to the repo root; rename the `notifyX/notifyX/` package to `config/`.
- [x] Split settings into `config/settings/{base,development,test,production}.py`; keep the existing production validation; switch to `DJANGO_SETTINGS_MODULE`.
- [x] Move `notifications` to `apps/notifications/`; remove the stub view and `app_name = "myapp"`.
- [x] Replace `requirements.txt` with `requirements/{base,development,production}.txt`; pin `psycopg` and `python-decouple`; remove `channels`.
- [x] Add `pyproject.toml` (ruff with `S` rules, coverage) and `.pre-commit-config.yaml`.
- [x] `docker-compose.yml` with `postgres`, `redis` (needed by the test settings' cache) and `mailpit` for local development.

**1.2 Test foundation** (see [testing-strategy.md §4–6](testing-strategy.md#4-folder-structure)), set up *before* feature code
- [x] `requirements/development.txt` with pinned pytest, pytest-django, pytest-cov, pytest-mock, factory-boy, ruff.
- [x] `pytest.ini` (settings module `config.settings.test`, strict markers, layer markers).
- [x] `config/settings/test.py`: dedicated test DB, Redis db 10–12, fake provider, dummy AWS credentials, short OTP TTL, logs capturable by `caplog`. (`OTP_HASH_SECRET` and the Fernet key come in Phase 3 with `cryptography`.)
- [x] `tests/` layout (`unit/`, `api/`, `integration/`, `security/`, `reliability/`, `e2e/`) plus `load_tests/`.
- [x] `tests/conftest.py`: folder-based markers, `api_client`, Redis flush guard (`tests/helpers.py`), `tests/factories.py`.
- [x] Fixtures that need later models, added with their tasks: `client_app`, `other_client_app`, `auth_client` (1.4); `notification_payload` and `order_receipt_template` (1.6); `fake_provider` (1.7).
- [x] Smoke check: `python -m pytest` runs green with `--strict-markers`. It has 22 smoke tests (`tests/unit/test_helpers.py`, `tests/unit/test_test_environment.py`) rather than an empty suite, because pytest exits 5 when no tests are collected.

**1.3 Core building blocks** — `apps/core`
- [x] Abstract `TimeStampedModel` and `UUIDModel`.
- [x] `NotifyXError` hierarchy and DRF exception handler with the error envelope. (Phase 1 errors only: `NotFound`, `TemplateError`, `ServiceUnavailable`, `InvalidTransition`; Django `handler404`/`handler500` also return the envelope.)
- [x] Request-ID middleware (accepts `X-Request-ID` or generates one; echoed in the response).
- [x] Cursor pagination defaults; `ClientScopedViewSet` base.
- [x] `apps/core/validators.py`: `validate_recipient()`.

**1.4 API clients** — `apps/clients`
- [x] `APIClient` model (prefix + SHA-256 hash, `from_email`, `is_active`).
- [x] `ApiKeyAuthentication` (`Authorization: Api-Key <key>`), constant-time comparison.
- [x] `create_api_client` management command (prints the key once); admin with deactivate and rotate actions.

**1.5 Email templates** — `apps/email_templates`
- [x] `EmailTemplate` model (versioned, immutable rows, `nulls_distinct=False` unique constraint).
- [x] `rendering.py`: Jinja2 `SandboxedEnvironment` (the stricter `ImmutableSandboxedEnvironment` subclass), HTML autoescape, `StrictUndefined`; `validate_template()` and `render_email()`.
- [x] `POST /api/v1/templates/`, `GET` list/detail, `PUT` creates a new version.

**1.6 Notifications** — `apps/notifications`
- [x] `Notification` model with status, kind, priority, timestamps, indexes (architecture §7). (Phase 1 columns only; OTP, idempotency and `delivered_at` columns come in their phases.)
- [x] `enums.py` with statuses and the transition table; `services.transition()` as a conditional `UPDATE`.
- [x] `POST /api/v1/notifications/` (validates and test-renders the template), `GET` detail, `GET` list with filters (`status`, `kind`, `recipient`, `created_after`, `created_before`; django-filter).

**1.7 Providers and basic sending** — `apps/providers`
- [x] `EmailProvider` protocol, `EmailMessage`, `SendResult`, `TransientProviderError`, `PermanentProviderError`.
- [x] `ConsoleProvider`, `SMTPProvider` (Mailpit), `FakeProvider` (records sends per notification, `reset()`); `registry.get_provider()`. `SMTPProvider` uses Django's `EmailMultiAlternatives` + `get_connection()`; production refuses `console`/`fake`.
- [x] `services.deliver(notification_id)`: render → send → `SENT` / `FAILED`. Called **synchronously** by the API in this phase (through `send_now()`, which does `PENDING → QUEUED` first); it becomes the Celery task body in Phase 2. In Phase 1 every failure is final (`FAILED` + `last_error_code`); retries come in Phase 4.

**1.8 Docs**
- [x] drf-spectacular: `/api/schema/` and `/api/docs/` list every endpoint built so far; `manage.py spectacular --fail-on-warn` passes. Docs open without a key (user decision); `Api-Key` shown as the `ApiKeyAuth` scheme; Swagger UI pinned to 5.35.1. Test: `api/test_api_docs.py`.

### Acceptance criteria

1. `docker compose up -d postgres mailpit` → `python manage.py migrate` → `create_api_client demo` works.
   *Evidence:* ✅ 2026-12-04: `POSTGRES_PORT=5433 docker compose up -d postgres mailpit` (the native PostgreSQL 18 keeps 5432), then `migrate` applied every migration on the fresh container and `create_api_client demo` created the client.
2. Create a template, `POST` a notification → the email appears in the Mailpit UI; `GET` shows `SENT` with `sent_at`.
   *Evidence:* ✅ manual run 2026-12-04 (client `demo1`, template `welcome`): `202 SENT`, GET `SENT` with `sent_at`; the Mailpit API shows the email with the same Message-ID as `provider_message_id` (memory.md work log). Automated: `api/test_notification_api.py::test_create_sends_and_returns_202_with_the_result`.
3. A template with an undefined variable is rejected with `400 template_error`; a syntax error returns the line number.
   *Evidence:* ✅ `api/test_notification_api.py::test_an_undefined_variable_is_a_template_error`, `api/test_template_api.py::test_a_syntax_error_returns_400_with_the_line_number`.
4. Client B reading client A's notification or template gets `404`.
   *Evidence:* ✅ `security/test_api_permissions.py` (templates and notifications: detail, new version, list).
5. A sandbox-escape attempt (e.g. `{{ ''.__class__.__mro__ }}`) fails to render.
   *Evidence:* ✅ `security/test_template_sandbox.py`.

### Tests

- **Unit:**
  - `unit/test_email_renderer.py`: rendering, autoescape, undefined variable → `TemplateError`, syntax error line number.
  - `unit/test_validators.py`: `validate_recipient()` rejects malformed, CR/LF and over-length input.
  - `unit/test_state_machine.py`: every allowed and disallowed transition.
- **API:**
  - `api/test_authentication.py`: missing, invalid and inactive key → `401`.
  - `api/test_notification_api.py`: valid request, invalid payload, missing fields, invalid email, invalid priority, unknown template, status retrieval, pagination and filters, error envelope.
  - `api/test_template_api.py`: create, list, version, syntax error.
- **Security:**
  - `security/test_api_permissions.py`: cross-tenant `404` for every endpoint.
  - `security/test_template_sandbox.py`: sandbox-escape payloads.
- **Other:** provider error mapping to `FAILED` (with `FakeProvider`); versioning (old notifications keep their template version).

### Out of scope

Redis, Celery, OTP, retries, SES, webhooks, metrics.

### What this phase demonstrates

Clean Django project structure, a well-modelled domain, a safe template engine and multi-tenant API design.

---

## Phase 2 — Asynchronous processing

**Goal:** Move delivery out of the request path, and isolate OTP traffic from bulk traffic with dedicated worker pools.
**Week:** 2 · **PRD:** FR-2.1 (async), FR-2.7, FR-5.1–5.4
**Testing focus:** Unit + integration

### Tasks

**2.1 Redis and Celery setup**
- [ ] Add `redis` to compose with `docker/redis/redis.conf` (`noeviction`, AOF).
- [ ] `config/celery.py` and `config/__init__.py`; autodiscover tasks.
- [ ] Celery settings from [architecture.md §9](architecture.md#9-queue-topology-and-celery-configuration): JSON only, `acks_late`, `reject_on_worker_lost`, `ignore_result`, time limits, `visibility_timeout`.
- [ ] Startup check: max retry countdown < `visibility_timeout`, otherwise raise `ImproperlyConfigured`.

**2.2 Queues and routing**
- [ ] `apps/notifications/routing.py`: queues `otp`, `bulk`, `maintenance`; `CELERY_TASK_ROUTES` by task name.
- [ ] Priority mapping (`high`/`normal`/`low` → broker priority) for the `bulk` queue. Write a test that shows the actual ordering behavior on Redis.

**2.3 Tasks and async flow**
- [ ] `send_email` and `send_otp_email` tasks wrapping `services.deliver()` (the OTP task is a thin stub until Phase 3).
- [ ] API: create notification → `transaction.on_commit(publish)` → return `202`. Statuses `PENDING → QUEUED → PROCESSING → SENT`.
- [ ] Worker re-checks status before sending (no-op if not `QUEUED`).
- [ ] Record `queued_at` and `processing_started_at` with the DB clock.

**2.4 Dedicated workers**
- [ ] Compose services `worker-otp` (`-Q otp`, prefetch 1) and `worker-bulk` (`-Q bulk,maintenance`), with concurrency set separately.
- [ ] Optional: Flower in a `dev` compose profile.

**2.5 Celery test setup**
- [ ] Add `celery[pytest]` to `requirements/development.txt`; register `celery.contrib.pytest` in `tests/conftest.py`.
- [ ] `tests/integration/conftest.py`: `notifyx_worker` fixture (`start_worker` on `config.celery.app`, solo pool, real queues, test broker db 10); `tests/helpers.py`: `wait_for_status()`.

**2.6 Isolation smoke test** (formal benchmark is Phase 6)
- [ ] Script: enqueue 1,000 bulk emails with `FakeProvider` latency 500 ms, then send 10 OTP-kind notifications; record OTP queue wait.

### Acceptance criteria

1. With `FAKE_PROVIDER_LATENCY_MS=2000`, `POST /notifications/` still responds in well under 2 s. The API does not wait for the provider.
2. OTP-kind tasks land only on `otp`; standard tasks land only on `bulk` (asserted via routing test and broker inspection).
3. With `worker-bulk` stopped, OTP-kind notifications are still delivered.
4. In the smoke test, OTP-kind notifications are processed while the bulk backlog is still draining (numbers noted, not claimed).

### Tests

- **Unit (mocks, no broker):**
  - `unit/test_tasks.py`: each task calls the right service with the notification ID.
  - Routing by task name; client `priority` can never select `otp`.
  - `on_commit` registration checked with `django_capture_on_commit_callbacks`.
- **Integration (real PostgreSQL + Redis + embedded worker, `transaction=True`):**
  - `integration/test_celery_worker.py`: task published after commit to the correct queue with IDs only; a rolled-back transaction publishes nothing; the worker receives and processes it.
  - `integration/test_notification_flow.py`: API → `QUEUED` → `PROCESSING` → `SENT`; `FakeProvider` called once; timestamps ordered.
  - Duplicate task delivery for an already-`SENT` notification is a no-op.
- **Never** use `CELERY_TASK_ALWAYS_EAGER` to "test" Celery.

### Out of scope

Real OTP generation (Phase 3), retries/outbox/DLQ (Phase 4).

### What this phase demonstrates

Asynchronous design, Celery routing, and why separate worker pools beat message priority alone.

> **Known gap, kept deliberately until Phase 4:** if Redis is down at `on_commit`, the notification stays `PENDING` forever. Phase 4 reproduces this in a test, then fixes it with the outbox.

---

## Phase 3 — Secure OTP service

**Goal:** Generate, deliver and verify OTPs without the code ever existing in plaintext at rest, in transit or in logs.
**Week:** 3 · **PRD:** FR-4.1–4.11, FR-1.6, FR-3.6
**Testing focus:** Unit + API + security

### Tasks

**3.1 Configuration and crypto**
- [ ] Settings: `OTP_TTL_SECONDS` (60–900), `OTP_MAX_ATTEMPTS`, `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_SENDS_PER_HOUR`, `OTP_HASH_SECRET`, `OTP_ENCRYPTION_KEY` (required in production).
- [ ] `apps/core/crypto.py`: HMAC helper, Fernet helper, recipient hash.
- [ ] Pure helpers in `apps/otp/services.py`, written test-first: `generate_otp()`, `hash_otp()`, `verify_otp_hash()`, `is_expired(expires_at, now)`.

**3.2 OTP store** — `apps/otp/store.py`
- [ ] Keyspace from [architecture.md §8](architecture.md#8-redis-design) on Redis db 2.
- [ ] Lua script: invalidate previous challenge + create challenge hash + delivery key + active pointer, atomically, with TTL.
- [ ] Lua script: verify attempt (`EXISTS` → `HINCRBY attempts` → return attempts and hash).

**3.3 Send flow** — `POST /api/v1/otp/send/`
- [ ] Cooldown (`SET NX EX`) and hourly cap (`INCR`) → `429` + `Retry-After`.
- [ ] Generate the code with `secrets`; create the challenge; create the `Notification(kind=OTP)` **without the code**, with `otp_challenge_id` and `expires_at`.
- [ ] Cancel the superseded challenge's notification if still `PENDING`/`QUEUED`.
- [ ] Redis unavailable → `503 service_unavailable`.

**3.4 Delivery** — `send_otp_email`
- [ ] Read the delivery key; missing → `CANCELLED`; otherwise decrypt, render, send, delete the key → `SENT`.

**3.5 Verify flow** — `POST /api/v1/otp/verify/`
- [ ] Constant-time compare; success only if `DEL` returns 1 (single use); errors `otp_invalid` (with `attempts_remaining`), `otp_expired`, `otp_attempts_exceeded`.
- [ ] Challenge bound to the calling client (other clients get `otp_expired`).

**3.6 Rate limiting and templates**
- [ ] DRF scoped throttles per client for all endpoints (`notifications`, `otp_send`, `otp_verify`, `templates`), backed by Redis db 1.
- [ ] Data migration seeding the system `otp_default` template.
- [ ] Logging filter that drops OTP-like fields (interim, until structlog in Phase 5).

### Acceptance criteria

1. Full flow: send → code arrives in Mailpit → verify succeeds once; a second verify with the same code fails.
2. After 5 wrong codes the challenge is gone, even when the 5 attempts are sent in parallel.
3. A new send invalidates the previous code; the previous code fails verification.
4. Resend within 60 s returns `429` with `Retry-After`.
5. With the worker stopped until after expiry, the OTP email is **not** sent and the notification ends `CANCELLED`.
6. **Secrecy test passes:** the plaintext code is absent from all Redis keys and values, all DB rows, captured broker messages and captured logs.

### Tests

- **Unit:** `unit/test_otp.py`
  - Six digits, leading zeros kept, `secrets` used (not `random`).
  - Hash is not plaintext, and HMAC includes `challenge_id`.
  - Wrong code and wrong challenge are rejected.
  - `is_expired()` boundaries with explicit `now`.
- **Integration:** `integration/test_otp_store.py`
  - Keys created with the configured TTL.
  - Lua scripts atomic; a new challenge invalidates the old one.
- **API:** `api/test_otp_api.py`
  - `202` send response without the code; verify success, `otp_invalid` with `attempts_remaining`, `otp_expired`, `otp_attempts_exceeded`.
  - Cooldown and hourly cap → `429` + `Retry-After`; per-client throttles.
  - Redis down → `503`.
- **Security:** `security/test_otp_security.py`
  - The secrecy scan (Redis db 10–12, DB rows, broker messages, `caplog`).
  - Concurrent verify race: one success; concurrent wrong attempts never exceed the max.
  - Cross-client verify fails; expired code (via `PEXPIRE`) fails and is never delivered; a replaced code fails.

### Out of scope

SES (OTP emails go through Mailpit), structured logging (Phase 5).

### What this phase demonstrates

Applied security engineering: secure randomness, keyed hashing, encryption, atomic Redis operations, brute-force defense and expiry semantics.

---

## Phase 4 — Reliability and fault tolerance

**Goal:** No accepted notification is lost or silently stuck, transient failures recover on their own, and duplicates are minimized and recorded.
**Week:** 4 · **PRD:** FR-6.1–6.7, FR-2.3, FR-6.6 (SES)
**Testing focus:** Integration + failure injection

### Tasks

**4.1 Reproduce the gap first**
- [ ] Integration test: stop Redis → `POST` notification → assert it is stuck `PENDING`. This test must **fail after** the outbox is added (invert the assertion).

**4.2 Transactional outbox**
- [ ] `OutboxEvent` model with a partial index on unpublished events.
- [ ] Write the notification and its event in one transaction; the `on_commit` fast path claims its own event with `SKIP LOCKED`.
- [ ] `run_outbox_relay` management command: batch claim with `FOR UPDATE SKIP LOCKED`, publish, mark, backoff on failure, graceful shutdown on SIGTERM.
- [ ] Compose service `outbox-relay`.

**4.3 Idempotent processing**
- [ ] Worker claims the row via `transition(QUEUED → PROCESSING)`; zero rows updated means no-op.
- [ ] `PROCESSING` lease: reclaim only if `processing_started_at` is older than the lease (60 s).
- [ ] `NotificationAttempt` row per attempt with outcome, error code and duration.
- [ ] API `Idempotency-Key`: unique per client + request fingerprint; replay → `200` with the original; different body → `409`.

**4.4 Retries and failure handling**
- [ ] `retry.py`: `calculate_retry_delay(kind, retry_number)`, exponential backoff with full jitter and per-kind caps (architecture §5.3).
- [ ] Error classification table (rules §7.3) implemented in the task wrapper.
- [ ] OTP retries never exceed the OTP's expiry.

**4.5 Dead-letter store**
- [ ] `DeadLetter` model; created on retries exhausted or unhandled exception.
- [ ] Admin list with filters; `replay_dead_letters` command (`--id`, `--reason`, `--since`, `--dry-run`) and admin action. OTP notifications are never replayed.

**4.6 Amazon SES provider**
- [ ] `SESProvider` using boto3 `sesv2.send_email`: configuration set, `notification_id` email tag, timeouts, botocore retries disabled.
- [ ] Map SES/botocore errors to transient vs permanent (unit-tested with `Stubber`).
- [ ] Verify sender identity and one test recipient in the SES sandbox; one manual end-to-end send (ask before touching AWS).

**4.7 Maintenance and fault injection**
- [ ] Beat tasks on `maintenance`: `recover_stale_processing` (every minute), `prune_outbox` (daily, published > 7 days).
- [ ] `FakeProvider` fault injection: `latency_ms`, `transient_rate`, `permanent_rate`, `mode="timeout"`, `mode="accept_then_timeout"`. Sends are recorded per notification in memory, or in Redis (`fake:sends`) when workers run in separate containers, for duplicate counting.
- [ ] Add `botocore` `Stubber`-based SES tests (no new dependency).

### Acceptance criteria

1. **Redis outage:** stop Redis for 60 s during a 1,000-notification run → after restart, all 1,000 reach `SENT`; none lost.
2. **Worker crash:** kill `worker-bulk` mid-run → all notifications reach a terminal state; duplicates counted and reported.
3. **Transient failures:** with 20% transient rate → ≥ 99% `SENT`, the rest in `DeadLetter`, none stuck in `QUEUED`/`PROCESSING`.
4. A permanent error is attempted exactly once and ends `FAILED`.
5. Replaying a dead letter delivers it, and `replay_count` increments.
6. The same `Idempotency-Key` twice creates one notification.
7. **Accepted-then-timeout:** the duplicate it causes is detected, counted and documented as a known at-least-once limitation.

### Tests

Every scenario in [testing-strategy.md §11](testing-strategy.md#11-reliability-and-failure-testing) has a test.

- **Unit:**
  - `unit/test_retry_policy.py`: delays grow exponentially, stay within `[0, cap]`, OTP vs standard caps.
  - `unit/test_error_classification.py`: each exception → action per rules §7.3.
  - SES request shape (tags, configuration set) and error mapping via `Stubber`.
- **Integration (`transaction=True`):** `integration/test_outbox.py`
  - The notification and its outbox event commit or roll back together.
  - The gap test from 4.1, now inverted.
  - Two relays running concurrently publish each event once under normal operation.
  - The relay backs off while the broker is down.
- **Reliability:**
  - `reliability/test_broker_outage.py`: Redis unavailable → event stays unpublished → published after recovery.
  - `reliability/test_provider_failures.py`: timeout → retry; permanent rejection → one attempt, `FAILED`; accepted-then-timeout → two sends recorded and asserted.
  - `reliability/test_retries.py`: backoff then `SENT`; exhaustion → `DeadLetter`; OTP expired before send → `CANCELLED`.
  - `reliability/test_duplicate_processing.py`: same job twice → one send; stale `PROCESSING` reclaimed after the lease.
- **API:** `Idempotency-Key` replay (`200`) and conflict (`409`).

### Out of scope

Webhooks and `DELIVERED` status (Phase 5).

### What this phase demonstrates

Distributed-systems reliability: the dual-write problem and the outbox fix, at-least-once with idempotency, backoff with jitter, dead-letter handling, and fault-injection testing.

---

## Phase 5 — Monitoring and tracking

**Goal:** Know what happened to every email, and see the system's health at a glance.
**Week:** 5 · **PRD:** FR-7.1–7.5, FR-8.1–8.3
**Testing focus:** API + webhook + integration

### Tasks

**5.1 Provider webhooks**
- [ ] `ProviderEvent` model (unique `provider_event_id`).
- [ ] `sns.py`: signature verification (SignatureVersion 1 and 2), `SigningCertURL` host validation, certificate cache, `TopicArn` allowlist.
- [ ] `POST /api/v1/webhooks/email/`: subscription confirmation via boto3; store event; apply transition; response codes per architecture §5.4.
- [ ] `documentation/ses-setup.md`: configuration set → SNS topic → HTTPS subscription; event types Delivery, Bounce, Complaint, Reject.
- [ ] Test fixtures: saved sample SNS payloads for every event type, signed with a test certificate, under `tests/fixtures/sns/`. Use a tunnel (e.g. cloudflared) only for one real end-to-end check.

**5.2 Delivery and bounce tracking**
- [ ] `ses_events.py`: map Delivery → `DELIVERED`, permanent Bounce → `BOUNCED`, transient Bounce and Complaint → recorded only.
- [ ] Correlate by `notification_id` tag, falling back to `provider_message_id`.
- [ ] Monotonic transitions (out-of-order events ignored); `delivered_at` recorded.
- [ ] Notification detail endpoint includes attempts and provider events.
- [ ] Beat task `prune_raw_payloads` (30 days).

**5.3 Analytics** — `GET /api/v1/analytics/`
- [ ] Counts by status; delivery, bounce and complaint rates; avg and p95 queue wait and end-to-end by kind; retry counts; date range ≤ 31 days.

**5.4 Structured logging**
- [ ] structlog setup (JSON in production, console in dev); request middleware and Celery signal bindings.
- [ ] Redaction processor (OTP, keys, auth headers, context) and recipient masking; replaces the Phase 3 interim filter.

**5.5 Metrics and dashboards**
- [ ] `apps/core/metrics.py` with the metrics from architecture §14; prometheus_client multiprocess mode.
- [ ] django-prometheus for HTTP/DB metrics; worker metrics endpoint; celery-exporter container (task events enabled).
- [ ] Prometheus and Grafana in compose with a provisioned datasource and the "NotifyX Overview" dashboard.

### Acceptance criteria

1. A real SES test send ends `DELIVERED` via the webhook; the SES bounce simulator address ends `BOUNCED`; the complaint simulator is recorded.
2. A forged webhook (bad signature, foreign cert URL or unknown topic) returns `403` and changes nothing.
3. The same SNS message delivered twice creates one `ProviderEvent`.
4. Grafana shows OTP vs bulk queue wait, queue lengths, send outcomes and outbox lag during a smoke run.
5. Log capture of a full OTP flow contains no code, key or unmasked recipient.

### Tests

- **Unit:**
  - `unit/test_ses_events.py`: parsing and status mapping for each event type.
  - Redaction processor masks OTPs, keys, auth headers, context and recipients.
- **API:**
  - `api/test_webhook_api.py`: `200` stored/duplicate, `403` invalid signature or topic, `400` malformed; subscription confirmation via a mocked boto3 call.
  - `api/test_analytics_api.py`: aggregates against known factory data; range > 31 days → `400`; tenant-scoped.
- **Integration:** `integration/test_provider_webhook.py`
  - Event stored once, and the notification moves `SENT → DELIVERED` / `BOUNCED`.
  - Out-of-order events don't regress status (Delivery after Bounce).
  - Uncorrelated events are stored with a null notification.
- **Security:** `security/test_webhook_security.py`
  - Signature verification with fixture certificates.
  - `http://` and non-AWS cert URLs rejected; unknown topics rejected.
  - Logs of a full OTP flow contain no code, key or unmasked recipient.

### Out of scope

Alerting rules (Could), load testing (Phase 6).

### What this phase demonstrates

Observability: lifecycle tracking, webhook security, structured logs and metrics that make claims verifiable.

---

## Phase 6 — Production readiness

**Goal:** Ship it. Containerize, test end to end, measure under load, document and deploy.
**Week:** 6 · **PRD:** FR-8.4, FR-9.1–9.4, NFR-P1–P5, NFR-R1–R4, NFR-Q1–Q5
**Testing focus:** Full regression + end-to-end + load + CI/CD

### Tasks

**6.1 Docker**
- [ ] Multi-stage `Dockerfile` on `python:3.14-slim`, non-root user, gunicorn.
- [ ] Full `docker-compose.yml`: api, worker-otp, worker-bulk, outbox-relay, beat, postgres, redis, prometheus, grafana, celery-exporter; `mailpit` and `flower` in a `dev` profile; healthchecks; migrations run as a one-off `migrate` service, not on every container start.

**6.2 Testing and regression**
- [ ] Fill gaps in every layer (unit, API, integration, security, reliability) against the checklists in [testing-strategy.md §7–12](testing-strategy.md#7-unit-testing).
- [ ] Coverage ≥ 80% overall on `apps/` and ≥ 90% on `apps/otp/`.
- [ ] End-to-end tests in `tests/e2e/` over HTTP against the compose stack (`E2E_BASE_URL`): send → `SENT`; OTP send → code read from the fake provider's Redis records → verify.
- [ ] Health endpoints `/health/live/` and `/health/ready/` (DB + Redis), with tests.

**6.3 Load testing** — `load_tests/locustfile.py` + `load_tests/README.md`
- [ ] Scenario 0 (**baseline**): 100 OTP requests with no bulk traffic, dedicated pools.
- [ ] Scenario A (**isolation**): 10,000 bulk + 100 OTP with dedicated worker pools; `FakeProvider` latency 100 ms.
- [ ] Scenario B (**control**): same load with a single shared worker pool, to show the isolation effect.
- [ ] Scenario C: API latency (p50/p95/p99) at increasing request rates.
- [ ] Scenario D: fault runs (Redis stop, worker kill, 20% transient failures).
- [ ] Measure: API p50/p95/p99, OTP queue wait, OTP delivery latency, bulk throughput, failed and retried jobs, duplicate count, CPU and memory (`docker stats`).
- [ ] Record in `documentation/benchmarks.md`: hardware, config, commands, raw numbers (median of ≥ 3 runs per scenario), and analysis of any missed target.

**6.4 API documentation**
- [ ] Polish drf-spectacular output: descriptions, examples, auth scheme, error envelope.
- [ ] `README.md`: overview, architecture diagram, quick start, API usage, design decisions, **measured** results.

**6.5 CI/CD** — `.github/workflows/ci.yml` (skeleton in [testing-strategy.md §16](testing-strategy.md#16-ci-pipeline-github-actions))
- [ ] On every push and pull request:
  1. install dependencies;
  2. start PostgreSQL and Redis service containers;
  3. run unit, API, integration, security and reliability tests;
  4. coverage report with gates (80% overall, 90% OTP);
  5. Ruff lint and format check;
  6. `makemigrations --check` and `spectacular --fail-on-warn`;
  7. Docker build.
- [ ] E2E job: `docker compose up -d`, then `pytest tests/e2e/`.
- [ ] On `main` tag: build and push the image; deploy step for the chosen target.

**6.6 Cloud deployment** (choice per [prd.md §13](prd.md#13-open-questions) Q3; ask before creating AWS resources)
- [ ] Provision the target (default: EC2 + Compose; alternative: ECS Fargate + RDS + ElastiCache).
- [ ] Secrets in AWS SSM Parameter Store / Secrets Manager; IAM role for SES.
- [ ] Domain identity with DKIM, SPF and DMARC; request SES production access.
- [ ] HTTPS via a reverse proxy or load balancer; `/metrics`, `/admin/` and Flower not public.

### Acceptance criteria

1. `docker compose up` on a clean machine brings the full stack to healthy.
2. CI is green on a PR and fails if a test fails, lint fails, a migration is missing, or coverage drops below 80% overall / 90% OTP.
3. `documentation/benchmarks.md` contains scenarios 0 and A–D with real numbers. Targets met **or** misses explained.
4. The deployed instance sends a real email through SES and records `DELIVERED`.
5. The README's resume-style claims each link to a test or a benchmark entry.

### Tests

- **Full regression:** the whole suite green in CI.
- **End-to-end:** `e2e/test_notification_e2e.py`, `e2e/test_otp_e2e.py`.
- **Load and chaos:** scenarios 0 and A–D (Locust + `docker compose` chaos commands).
- **Health:** tests for both health endpoints, including readiness failing when Redis is down.

### Out of scope

Everything in [prd.md §12](prd.md#12-future-scope-not-planned).

### What this phase demonstrates

Production engineering: containers, CI/CD, controlled performance experiments and honest reporting.

---

## Claim → evidence checklist

From the overview §8: *"We will only retain claims corresponding to features actually implemented and tested."*

| Resume claim | Evidence required before claiming |
|---|---|
| Centralized async platform for OTPs and transactional email | Phase 2 + 3 acceptance; e2e smoke test |
| Dedicated Celery worker pools isolate OTP from bulk | Benchmark scenarios 0 vs A vs B with OTP p95 queue wait |
| Secure OTP with `secrets`, Redis TTL storage, rate limiting | `tests/security/test_otp_security.py` and `tests/api/test_otp_api.py` passing |
| Transactional outbox, idempotency, backoff, dead-letter queue | `tests/reliability/` passing + scenario D results |
| SES delivery with webhook bounce/delivery tracking | Phase 5 acceptance 1–3 on a real SES account |
| Docker, automated testing, performance benchmarking | CI badge, coverage report (≥ 80% / OTP ≥ 90%), `documentation/benchmarks.md` |
| Any number (latency, throughput, duplicate rate) | A dated run in `documentation/benchmarks.md` |
