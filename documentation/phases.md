# NotifyX — Delivery Phases

| | |
|---|---|
| **Last updated** | 2026-12-10 |
| **Related docs** | [prd.md](prd.md) · [architecture.md](architecture.md) · [rules.md](rules.md) |

The six phases follow the milestones in [NotifyX_Project_Overview.md](NotifyX_Project_Overview.md) §4. Phases are built **in order**. The overview's advice applies: understand how a notification is created, stored and tracked *before* adding Redis and Celery.

## Progress

| Phase | Theme | Week | Status |
|---|---|---|---|
| [1](#phase-1--core-notification-service) | Core notification service | 1 | ✅ Done (2026-12-04) |
| [2](#phase-2--asynchronous-processing) | Asynchronous processing | 2 | ✅ Done (2026-12-08) |
| [3](#phase-3--secure-otp-service) | Secure OTP service | 3 | ✅ Done (2026-12-09) |
| [4](#phase-4--reliability-and-fault-tolerance) | Reliability and fault tolerance | 4 | ✅ Done (2026-12-10; task 4.5, Amazon SES, deferred by the user: Gmail SMTP is the provider) |
| [5](#phase-5--monitoring-and-tracking) | Monitoring and tracking | 5 | ✅ Done (2026-12-11; 5.3, 5.4 and 5.5 built and checked on 2026-12-10, the user confirmed the Grafana dashboard on 2026-12-11; 5.1 and the SES parts of 5.2 deferred with SES by the user) |
| [6](#phase-6--production-readiness) | Production readiness | 6 | ⬜ Not started |

Status values: ⬜ Not started · 🟨 In progress · ✅ Done.

## Definition of done (every phase)

A phase is done only when **all** of these hold:

- [ ] Every task checkbox in the phase is ticked.
- [ ] Every acceptance criterion is demonstrated (command or check named next to it).
- [ ] `ruff check .` and `ruff format --check .` are clean; `makemigrations --check` reports no changes.
- [ ] New settings are in `.env.example` and in [architecture.md §13](architecture.md#13-configuration).
- [ ] Any deviation from [architecture.md](architecture.md) has been agreed and written back into the doc.
- [ ] No secrets committed; no OTPs or API keys in logs.
- [ ] Phase status in the table above is updated.
- [ ] [memory.md](memory.md) is updated: status, repository snapshot and work log ([rules.md §2.6](rules.md#26-project-memory-documentationmemorymd)).

---

## Phase 1 — Core notification service

**Goal:** Foundation. Create, store, render, send and track a notification **synchronously**, with clean structure and tenant isolation.
**Week:** 1 · **PRD:** FR-1.1–1.5, 1.7, FR-2.1–2.2, 2.4–2.6, FR-3.1–3.5, FR-6.6 (SMTP, fake), FR-9.1 (generated)

### Tasks

**1.1 Restructure the scaffold** (see [architecture.md §12.2](architecture.md#122-current-state--target))
- [x] Move the Django project to the repo root; rename the `notifyX/notifyX/` package to `config/`.
- [x] Split settings into `config/settings/{base,development,test,production}.py`; keep the existing production validation; switch to `DJANGO_SETTINGS_MODULE`.
- [x] Move `notifications` to `apps/notifications/`; remove the stub view and `app_name = "myapp"`.
- [x] Replace `requirements.txt` with `requirements/{base,development,production}.txt`; pin `psycopg` and `python-decouple`; remove `channels`.
- [x] Add `pyproject.toml` (ruff with `S` rules, coverage) and `.pre-commit-config.yaml`.
- [x] `docker-compose.yml` with `postgres`, `redis` (needed by the test settings' cache) and `mailpit` for local development.

**1.2** (test foundation) was removed from this plan on 2026-12-08.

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
- [x] drf-spectacular: `/api/schema/` and `/api/docs/` list every endpoint built so far; `manage.py spectacular --fail-on-warn` passes. Docs open without a key (user decision); `Api-Key` shown as the `ApiKeyAuth` scheme; Swagger UI pinned to 5.35.1.

### Acceptance criteria

1. `docker compose up -d postgres mailpit` → `python manage.py migrate` → `create_api_client demo` works.
   *Evidence:* ✅ 2026-12-04: `POSTGRES_PORT=5433 docker compose up -d postgres mailpit` (the native PostgreSQL 18 keeps 5432), then `migrate` applied every migration on the fresh container and `create_api_client demo` created the client.
2. Create a template, `POST` a notification → the email appears in the Mailpit UI; `GET` shows `SENT` with `sent_at`.
   *Evidence:* ✅ manual run 2026-12-04 (client `demo1`, template `welcome`): `202 SENT`, GET `SENT` with `sent_at`; the Mailpit API shows the email with the same Message-ID as `provider_message_id` (memory.md work log).
3. A template with an undefined variable is rejected with `400 template_error`; a syntax error returns the line number.
   *Evidence:* ✅ checked 2026-12-04 (memory.md work log).
4. Client B reading client A's notification or template gets `404`.
   *Evidence:* ✅ checked 2026-12-04 for templates and notifications: detail, new version, list (memory.md work log).
5. A sandbox-escape attempt (e.g. `{{ ''.__class__.__mro__ }}`) fails to render.
   *Evidence:* ✅ checked 2026-12-04 (memory.md work log).

### Out of scope

Redis, Celery, OTP, retries, SES, webhooks, metrics.

### What this phase demonstrates

Clean Django project structure, a well-modelled domain, a safe template engine and multi-tenant API design.

---

## Phase 2 — Asynchronous processing

**Goal:** Move delivery out of the request path, and isolate OTP traffic from bulk traffic with dedicated worker pools.
**Week:** 2 · **PRD:** FR-2.1 (async), FR-2.7, FR-5.1–5.4

### Tasks

**2.1 Redis and Celery setup**
- [x] Add `redis` to compose with `docker/redis/redis.conf` (`noeviction`, AOF).
- [x] `config/celery.py` and `config/__init__.py`; autodiscover tasks.
- [x] Celery settings from [architecture.md §9](architecture.md#9-queue-topology-and-celery-configuration): JSON only, `acks_late`, `reject_on_worker_lost`, `ignore_result`, time limits, `visibility_timeout`.
- [x] Startup check: max retry countdown < `visibility_timeout`, otherwise raise `ImproperlyConfigured`.

**2.2 Queues and routing**
- [x] `apps/notifications/routing.py`: queues `otp`, `bulk`, `maintenance`; `CELERY_TASK_ROUTES` by task name.
- [x] Priority mapping (`high`/`normal`/`low` → broker priority) for the `bulk` queue.

**2.3 Tasks and async flow**
- [x] `send_email` and `send_otp_email` tasks wrapping `services.deliver()` (the OTP task is a thin stub until Phase 3).
- [x] API: create notification → `transaction.on_commit(publish)` → return `202`. Statuses `PENDING → QUEUED → PROCESSING → SENT`. `publish()` writes `QUEUED` first, then sends the task (user decision 2026-12-08).
- [x] Worker re-checks status before sending (no-op if not `QUEUED`).
- [x] Record `queued_at` and `processing_started_at` with the DB clock.

**2.4 Dedicated workers**
- [x] Compose services `worker-otp` (`-Q otp`, prefetch 1) and `worker-bulk` (`-Q bulk,maintenance`), with concurrency set separately (`WORKER_OTP_CONCURRENCY`, `WORKER_BULK_CONCURRENCY`). They run a development image (`Dockerfile`, user decision 2026-12-08) against the host's development PostgreSQL.
- Optional, deferred: Flower in a `dev` compose profile. The user wants a queue dashboard after every phase is done (decision 2026-12-08).

**2.5 Isolation check** (formal benchmark is Phase 6)
- [x] Script: enqueue 1,000 bulk emails with `FakeProvider` latency 500 ms, then send 10 OTP-kind notifications; record OTP queue wait. `load_tests/isolation_check.py`; `FAKE_PROVIDER_LATENCY_MS` added to `FakeProvider` for it.

### Acceptance criteria

1. With `FAKE_PROVIDER_LATENCY_MS=2000`, `POST /notifications/` still responds in well under 2 s. The API does not wait for the provider.
   *Evidence:* ✅ 2026-12-08, workers on the fake provider at 2000 ms: five POSTs through the full Django stack (in-process client, dev database) answered `202 QUEUED` in 541 (cold), 21, 22, 25 and 26 ms; the workers then took 2025 to 2038 ms per send and all five ended `SENT` (memory.md work log).
2. OTP-kind tasks land only on `otp`; standard tasks land only on `bulk` (checked by broker inspection).
   *Evidence:* ✅ 2026-12-08, workers stopped, one of each published, then every list in Redis db 0 read with redis-py `LRANGE` (in `manage.py shell`): `notifications.send_email` was only in `bulk` (priority list 3) and `notifications.send_otp_email` only in `otp`.
3. With `worker-bulk` stopped, OTP-kind notifications are still delivered.
   *Evidence:* ✅ 2026-12-08 on the real containers: `worker-otp` sent an OTP-kind email (in Mailpit) while a standard one stayed `QUEUED`; after `worker-bulk` started again, the standard one was sent.
4. In the isolation check, OTP-kind notifications are processed while the bulk backlog is still draining (numbers noted, not claimed).
   *Evidence:* ✅ 2026-12-08, two runs of `load_tests/isolation_check.py` (8 bulk and 4 OTP processes, 500 ms latency): all 10 OTPs were sent while 777 and 768 standard emails were still waiting; 0 failed. Noted, not claimed: OTP queue wait median 2946 and 2568 ms, bulk 7.8 and 8.5 emails/s. Both are slowed by a new database connection per task (memory.md item 39), to be fixed before the Phase 6 benchmarks.

### Out of scope

Real OTP generation (Phase 3), retries/outbox/DLQ (Phase 4).

### What this phase demonstrates

Asynchronous design, Celery routing, and OTP isolation with a dedicated worker pool. The comparison with a single shared pool (why separate pools beat message priority alone) is measured in Phase 6, scenario B.

> **Known gaps, kept deliberately until Phase 4:** a notification can be left without a task that will finish it.
> - Redis is down at `on_commit`: it stays `QUEUED` with no task (WARNING `notification_publish_failed`). Phase 4 (4.1) fixes it with the outbox.
> - A database error when the worker claims it: the task fails and is acknowledged, and the row stays `QUEUED`. Phase 4 (4.3) classifies and retries it.
> - The worker dies or hits the 30 s hard time limit during a send: the row stays `PROCESSING`, and the redelivered task skips it. Phase 4 (4.2) adds the lease and `recover_stale_processing`.
>
> Each log line names its notification (`notification_id=...`, interim key=value format until structlog in Phase 5), and `GET /api/v1/notifications/?status=QUEUED` (or `PROCESSING`) with `created_before` lists such rows.
>
> **Closed in Phase 4 (2026-12-10):** the outbox and its relay, the retry of database errors, and the lease with `recover_stale_processing`.

---

## Phase 3 — Secure OTP service

**Goal:** Generate, deliver and verify OTPs without the code ever existing in plaintext at rest, in transit or in logs.
**Week:** 3 · **PRD:** FR-4.1–4.11, FR-1.6, FR-3.6

### Tasks

**3.1 Configuration and crypto**
- [x] Settings: `OTP_TTL_SECONDS` (60–900), `OTP_MAX_ATTEMPTS`, `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_SENDS_PER_HOUR`, `OTP_HASH_SECRET`, `OTP_ENCRYPTION_KEY` (required in production), plus `OTP_PURPOSES`. Checked at startup by `OtpConfig.ready()` (`apps/otp/conf.py`). Development derives the two keys from `SECRET_KEY` when `.env` has none (architecture D17, user decision 2026-12-09).
- [x] `apps/core/crypto.py`: HMAC helper, Fernet helper, recipient hash.
- [x] Pure helpers in `apps/otp/services.py`: `generate_otp()`, `hash_otp()`, `verify_otp_hash()`, `is_expired(expires_at, now)`.
- [x] `apps/core/redis.py`: one client per Redis database, 2 s timeouts, `REDIS_RETRY_ATTEMPTS` (default 1) retries on connection errors only (redis-py's default is 10).

**3.2 OTP store** — `apps/otp/store.py`
- [x] Keyspace from [architecture.md §8](architecture.md#8-redis-design) on Redis db 2.
- [x] Lua script: invalidate previous challenge + create challenge hash + delivery key + active pointer, atomically, with TTL. The same script checks the cooldown and hourly cap first, so a refused request changes nothing.
- [x] Lua script: verify attempt (`EXISTS` → `HINCRBY attempts` → return attempts and hash). Only the owning client's challenge is counted.

**3.3 Send flow** — `POST /api/v1/otp/send/`
- [x] Cooldown (`SET NX EX`) and hourly cap (`INCR`) → `429` + `Retry-After`.
- [x] Generate the code with `secrets`; create the challenge; create the `Notification(kind=OTP)` **without the code**, with `otp_challenge_id` and `expires_at` (migration `notifications 0002`).
- [x] Cancel the superseded challenge's notification if still `PENDING`/`QUEUED`.
- [x] Redis unavailable → `503 service_unavailable`.

**3.4 Delivery** — `send_otp_email`
- [x] Read the delivery key; missing → `CANCELLED`; otherwise decrypt, render, send, delete the key → `SENT`. Built on `services.deliver()` hooks, so standard emails are unchanged.

**3.5 Verify flow** — `POST /api/v1/otp/verify/`
- [x] Constant-time compare; success only if `DEL` returns 1 (single use); errors `otp_invalid` (with `attempts_remaining`), `otp_expired`, `otp_attempts_exceeded`.
- [x] Challenge bound to the calling client (other clients get `otp_expired`).

**3.6 Rate limiting and templates**
- [x] DRF scoped throttles per client for all endpoints (`notifications`, `otp_send`, `otp_verify`, `templates`), backed by Redis db 1 (`apps/clients/throttles.py`: atomic fixed-window counter; allows requests if Redis db 1 is down; architecture D18, user decision 2026-12-09).
- [x] Data migration seeding the system `otp_default` template (`email_templates 0002`); `resolve()` falls back to system templates, a client's own template of the same name wins (FR-3.6). `GET /templates/` still lists only the client's own templates (architecture D19, user decision 2026-12-09).
- [x] Logging filter that drops OTP-like fields (interim, until structlog in Phase 5): `RedactSecretsFilter` on the console handler.

### Acceptance criteria

All six were run on 2026-12-09 against the live development stack (API on port 8001, Docker workers on SMTP, Mailpit), and again as temporary tests (59 passed, then deleted; rules.md golden rule 8).

1. Full flow: send → code arrives in Mailpit → verify succeeds once; a second verify with the same code fails.
   *Evidence:* ✅ 2026-12-09: `202`, email "Your verification code" in Mailpit, first verify `200 {"verified": true}`, second `400 otp_expired`.
2. After 5 wrong codes the challenge is gone, even when the 5 attempts are sent in parallel.
   *Evidence:* ✅ 2026-12-09: 5 parallel wrong codes over HTTP gave 4 `otp_invalid` and 1 `otp_attempts_exceeded`; the right code then got `otp_expired`. Temporary test: 20 parallel wrong codes gave exactly 4 `otp_invalid`; 10 parallel right codes gave exactly 1 success.
3. A new send invalidates the previous code; the previous code fails verification.
   *Evidence:* ✅ 2026-12-09: old code `400 otp_expired`, new code `200`. An unsent superseded email ends `CANCELLED` (`otp_superseded`).
4. Resend within 60 s returns `429` with `Retry-After`.
   *Evidence:* ✅ 2026-12-09: first `202`, immediate resend `429 rate_limited`, `Retry-After: 60`.
5. With the worker stopped until after expiry, the OTP email is **not** sent and the notification ends `CANCELLED`.
   *Evidence:* ✅ 2026-12-09: `worker-otp` stopped, OTP with a 60 s life, 62 s wait, worker started: `CANCELLED`, `last_error_code otp_expired`, 0 emails in Mailpit.
6. **Secrecy check passes:** the plaintext code is absent from all Redis keys and values, all DB rows, captured broker messages and captured logs.
   *Evidence:* ✅ 2026-12-09: on the dev stack, the 4 codes read from Mailpit were absent from Redis db 0–2, the client's notification rows, the worker logs and the API server log. Temporary test: absent from Redis test dbs 10–12 (including the broker message before delivery), every row of every table, every captured log record and every API response.

### Out of scope

SES (OTP emails go through Mailpit), structured logging (Phase 5).

### What this phase demonstrates

Applied security engineering: secure randomness, keyed hashing, encryption, atomic Redis operations, brute-force defense and expiry semantics.

---

## Phase 4 — Reliability and fault tolerance

**Goal:** No accepted notification is lost or silently stuck, transient failures recover on their own, and duplicates are minimized and recorded.
**Week:** 4 · **PRD:** FR-6.1–6.7, FR-2.3, FR-6.6 (SES)

### Tasks

**4.1 Transactional outbox**
- [x] `OutboxEvent` model with a partial index on unpublished events (migration `notifications 0003`).
- [x] Write the notification and its event in one transaction; the `on_commit` fast path claims its own event with `SKIP LOCKED` (`outbox.dispatch()`; it never raises, and pauses 5 s after a broker error).
- [x] `run_outbox_relay` management command: batch claim with `FOR UPDATE SKIP LOCKED`, publish, mark, backoff on failure, graceful shutdown on SIGTERM. The claim is a 30 s reservation made in a short transaction, so no publish runs inside a transaction (rules golden rule 7).
- [x] Compose service `outbox-relay`.

**4.2 Idempotent processing**
- [x] Worker claims the row via `transition(QUEUED → PROCESSING)`; zero rows updated means no-op. (Done in Phase 1, task 1.7: `services.deliver()`.)
- [x] `PROCESSING` lease: reclaim only if `processing_started_at` is older than the lease (60 s, `PROCESSING_LEASE_SECONDS`).
- [x] `NotificationAttempt` row per attempt with outcome, error code and duration (written at the claim, closed with the result).
- [x] API `Idempotency-Key`: unique per client + request fingerprint; replay → `200` with the original; different body → `409`. Only on `POST /api/v1/notifications/`, not on OTP send (user decision 2026-12-10).

**4.3 Retries and failure handling**
- [x] `retry.py`: `calculate_retry_delay(kind, retry_number)`, exponential backoff with full jitter and per-kind caps (architecture §5.3).
- [x] Error classification table (rules §7.3): `services.deliver()` classifies and records, the task wrapper (`tasks._send`) turns the result into `self.retry(countdown=…)`. If the broker refuses the retry message, an outbox event with the same wait replaces it.
- [x] OTP retries never exceed the OTP's expiry.

**4.4 Dead-letter store**
- [x] `DeadLetter` model; created on retries exhausted or unhandled exception.
- [x] Admin list with filters; `replay_dead_letters` command (`--id`, `--reason`, `--since`, `--dry-run`) and admin action. OTP notifications are never replayed.

**4.5 Amazon SES provider**
> **Deferred by the user (2026-12-10):** NotifyX sends through Gmail SMTP (`SMTPProvider`). An `SESProvider` was written and checked with botocore's Stubber on 2026-12-10, then removed the same day at the user's request, together with boto3. No AWS resource was ever touched. `EMAIL_PROVIDER=ses` raises `ImproperlyConfigured`.

- [ ] `SESProvider` using boto3 `sesv2.send_email`: configuration set, `notification_id` email tag, timeouts, botocore retries disabled.
- [ ] Map SES/botocore errors to transient vs permanent.
- [ ] Verify sender identity and one test recipient in the SES sandbox; one manual end-to-end send (ask before touching AWS).

**4.6 Maintenance and fault injection**
- [x] Beat tasks on `maintenance`: `recover_stale_processing` (every minute), `prune_outbox` (daily, published > 7 days). The image runs as a non-root user that can't write to `/app`, so point beat's schedule file at a writable path (`--schedule /tmp/celerybeat-schedule`). Compose service `beat`. The recovery task also republishes a `QUEUED` row whose task was lost (`STALE_QUEUED_SECONDS`, 900 s).
- [x] `FakeProvider` fault injection: `transient_rate`, `permanent_rate`, `mode="timeout"`, `mode="accept_then_timeout"`. Sends are recorded per notification in memory, or in Redis (`fake:sends`) when workers run in separate containers, for duplicate counting. (Latency exists since Phase 2: `FAKE_PROVIDER_LATENCY_MS`.)

### Acceptance criteria

All seven were run on 2026-12-10 on the local Docker stack (workers, relay and beat on the fake provider, 8 bulk worker processes, native PostgreSQL) with `load_tests/reliability_check.py`, and again as temporary tests (69 passed, then deleted; rules.md golden rule 8). These are checks, not benchmarks.

1. **Redis outage:** stop Redis for 60 s during a 1,000-notification run → after restart, all 1,000 reach `SENT`; none lost.
   *Evidence:* ✅ run `be8bd67f`: Redis stopped 12:32:21 to 12:33:24 while 1,000 emails were being created (80 s). 1,000 `SENT`, 0 duplicates, 0 lost. 999 were sent within about 2 minutes of the restart; 1 task that reached Redis in the second it stopped was lost by the broker and republished by the recovery task 15 minutes later (`STALE_QUEUED_SECONDS` 900). 8 sends that were running when Redis went down were retried (2 attempts).
2. **Worker crash:** kill `worker-bulk` mid-run → all notifications reach a terminal state; duplicates counted and reported.
   *Evidence:* ✅ run `708400f3` (`docker kill` during the run, restart after 6 s; `STALE_QUEUED_SECONDS=60`, `RETRY_BACKOFF_MAX_SECONDS=30` for this run): 1,000 `SENT` 112 s after the start. 6 attempts were left without an outcome (the killed sends) and taken over after the lease. Duplicates counted: 0 (the fake provider had not accepted the 6 killed sends).
3. **Transient failures:** with 20% transient rate → ≥ 99% `SENT`, the rest in `DeadLetter`, none stuck in `QUEUED`/`PROCESSING`.
   *Evidence:* ✅ run `10e973e2` (`FAKE_PROVIDER_TRANSIENT_RATE=0.2`, default retry timing): 1,000 `SENT` (100%) in 192 s, 0 dead letters, 0 stuck. 1,216 attempts: 822 emails needed 1, 148 needed 2, 22 needed 3, 8 needed 4.
4. A permanent error is attempted exactly once and ends `FAILED`.
   *Evidence:* ✅ run `0b778340` (`FAKE_PROVIDER_PERMANENT_RATE=1`): 100 `FAILED`, 1 attempt each, 0 dead letters, 0 sends; no further attempt in the next 70 s.
5. Replaying a dead letter delivers it, and `replay_count` increments.
   *Evidence:* ✅ run `868e4566` (`FAKE_PROVIDER_MODE=timeout`): 20 `FAILED` after 6 attempts each, 20 dead letters `RETRIES_EXHAUSTED`. With healthy workers, `manage.py replay_dead_letters --reason RETRIES_EXHAUSTED --since …` (after a `--dry-run`) replayed 20: all 20 `SENT`, each dead letter's `replay_count` 1, 1 send each.
6. The same `Idempotency-Key` twice creates one notification.
   *Evidence:* ✅ `reliability_check.py idempotency` through the real API view: first POST `202`, second `200` with the same ID, same key with another body `409 idempotency_conflict`; 1 notification, 1 send. Temporary test: 6 racing requests with one key created 1 notification.
7. **Accepted-then-timeout:** the duplicate it causes is detected, counted and documented as a known at-least-once limitation.
   *Evidence:* ✅ run `b28a4992` (`FAKE_PROVIDER_MODE=accept_then_timeout`): 200 `SENT` with 2 attempts each; the fake provider accepted 400 sends, so 200 notifications were sent twice, counted by the report. Documented as the at-least-once limit in `services.py`, `providers/fake.py`, architecture §5.3 and §9 (decision D4).

### Out of scope

Webhooks and `DELIVERED` status (Phase 5).

### What this phase demonstrates

Distributed-systems reliability: the dual-write problem and the outbox fix, at-least-once with idempotency, backoff with jitter, dead-letter handling, and fault injection.

---

## Phase 5 — Monitoring and tracking

**Goal:** Know what happened to every email, and see the system's health at a glance.
**Week:** 5 · **PRD:** FR-7.1–7.5, FR-8.1–8.3

### Tasks

> **Scope without SES (user decision, 2026-12-10):** NotifyX sends through Gmail SMTP, which reports no delivery or bounce events. Task 5.1, the SES parts of 5.2 and acceptance criteria 1 to 3 are **deferred** together with task 4.5. Built: 5.3, 5.4, 5.5 and the attempts in the notification detail.

**5.1 Provider webhooks** (deferred with SES)
- [ ] `ProviderEvent` model (unique `provider_event_id`).
- [ ] `sns.py`: signature verification (SignatureVersion 1 and 2), `SigningCertURL` host validation, certificate cache, `TopicArn` allowlist.
- [ ] `POST /api/v1/webhooks/email/`: subscription confirmation via boto3; store event; apply transition; response codes per architecture §5.4.
- [ ] `documentation/ses-setup.md`: configuration set → SNS topic → HTTPS subscription; event types Delivery, Bounce, Complaint, Reject.
- [ ] One real end-to-end webhook check through a tunnel (e.g. cloudflared).

**5.2 Delivery and bounce tracking**
- [ ] `ses_events.py`: map Delivery → `DELIVERED`, permanent Bounce → `BOUNCED`, transient Bounce and Complaint → recorded only.
- [ ] Correlate by `notification_id` tag, falling back to `provider_message_id`.
- [ ] Monotonic transitions (out-of-order events ignored); `delivered_at` recorded.
- [x] Notification detail endpoint includes attempts (`attempts`: number, provider, outcome, error code, duration, times). Provider events: deferred with SES.
- [ ] Beat task `prune_raw_payloads` (30 days).

**5.3 Analytics** — `GET /api/v1/analytics/`
- [x] Counts by status and kind; sent and failed rates; avg and p95 queue wait and end-to-end by kind; retry and dead-letter counts; date range ≤ 31 days (`created_after`, `created_before`; default the last 7 days). App `apps/analytics` (startapp, no tables), throttle scope `analytics`. Delivery, bounce and complaint rates: deferred with SES.

**5.4 Structured logging**
- [x] structlog setup (JSON in production, console in dev); request middleware and Celery signal bindings. Replaces the interim key=value formatter (`apps/core/logging.py`, added in Phase 2) and adds `LOG_FORMAT`. Existing `logging.getLogger()` call sites are routed through the same structlog chain (`ProcessorFormatter`), so they were not rewritten.
- [x] Redaction processor (OTP, keys, auth headers, context) and recipient masking; replaces the Phase 3 interim filter.

**5.5 Metrics and dashboards**
- [x] `apps/core/metrics.py` with the metrics from architecture §14 (all but `notifyx_provider_events_total`, deferred with SES); prometheus_client multiprocess mode in the containers.
- [x] django-prometheus for HTTP metrics (`/metrics` on the API); worker and relay metrics endpoint (`METRICS_PORT`, 9100 in compose); celery-exporter container (task events enabled). Not used: django-prometheus's database backend wrapper, so there are no per-query DB metrics.
- [x] Prometheus and Grafana in compose with a provisioned datasource and the "NotifyX Overview" dashboard (12 panels). The three containers are in the compose profile `monitoring` (started 2026-12-10 with the user's go-ahead); Grafana is on host port 3030 (`GRAFANA_PORT`), because 3000 was taken on this machine. Queue lengths come from NotifyX's own gauge `notifyx_queue_length` (measured by the relay): celery-exporter 0.12.2 reads only a queue's first Redis list and so misses the other priorities.

### Acceptance criteria

1. A real SES test send ends `DELIVERED` via the webhook; the SES bounce simulator address ends `BOUNCED`; the complaint simulator is recorded. *Deferred with SES.*
2. A forged webhook (bad signature, foreign cert URL or unknown topic) returns `403` and changes nothing. *Deferred with SES.*
3. The same SNS message delivered twice creates one `ProviderEvent`. *Deferred with SES.*
4. Grafana shows OTP vs bulk queue wait, queue lengths, send outcomes and outbox lag during a smoke run.
   *Evidence:* ✅ 2026-12-10 (queries) and 2026-12-11 (the user looked at the dashboard), on the local stack (fake provider, 300 ms per send, 10% transient faults): all 5 Prometheus targets `up`; Grafana 13.3.3 healthy and the dashboard provisioned without errors. During a smoke run (600 bulk + 10 OTP emails, then 300 emails with Redis stopped for 25 s, then 40 notifications and one OTP through the API) every one of the 12 panel queries returned data from Prometheus: queue wait p95 about 1 s for `otp` against about 58 s for `bulk`; queue length up to 306 (`bulk`); send outcomes `success` and `transient_error`; 131 retries; outbox up to 67 unpublished events and 10.5 s lag during the outage; API requests and latency; created notifications and OTP verifications. The assistant did not log in to Grafana; the user logged in at http://localhost:3030 on 2026-12-11, opened "NotifyX Overview" and confirmed it ("dashboard theek hai").
5. Log capture of a full OTP flow contains no code, key or unmasked recipient.
   *Evidence:* ✅ 2026-12-10, temporary test (28 Phase 5 tests passed, then deleted): send, deliver, one wrong and one right verify through the API, captured with the real JSON formatter: the code, the wrong code, the API key and the recipient were absent; `otp_sent`, `email_sent`, `otp_verify_failed` and `otp_verified` were present. On the Docker stack, worker lines carry `task_id`, `task`, `queue`, `task_retries` and `notification_id`.

### Out of scope

Alerting rules (Could), load testing (Phase 6).

### What this phase demonstrates

Observability: lifecycle tracking, webhook security, structured logs and metrics that make claims verifiable.

---

## Phase 6 — Production readiness

**Goal:** Ship it. Containerize, measure under load, document and deploy.
**Week:** 6 · **PRD:** FR-8.4, FR-9.1–9.3, FR-9.5, NFR-P1–P5, NFR-R1–R4

### Tasks

**6.1 Docker**
- [x] Multi-stage `Dockerfile` on `python:3.14-slim`, non-root user, gunicorn. Built 2026-12-14 as `notifyx-app:dev` (405 MB, gunicorn 27.0.1, `config/gunicorn.py`); the same image runs the workers.
- [ ] Full `docker-compose.yml` (the `api` service exists since 2026-12-14, on the host's PostgreSQL, host port `API_PORT` 8001; so do the one-off `migrate` service and `docker-compose.bench.yml`, which puts the app on the compose `postgres` for benchmarks; the rest is open): api, worker-otp, worker-bulk, outbox-relay, beat, postgres, redis, prometheus, grafana, celery-exporter; `mailpit` and `flower` in a `dev` profile; healthchecks; migrations run as a one-off `migrate` service, not on every container start.

**6.2 Health endpoints**
- [ ] Health endpoints `/health/live/` and `/health/ready/` (DB + Redis).

**6.3 Load testing** — `load_tests/locustfile.py` + `load_tests/README.md`
- [x] Scenario 0 (**baseline**): 100 OTP requests with no bulk traffic, dedicated pools. Recorded 2026-12-14.
- [x] Scenario A (**isolation**): 10,000 bulk + 100 OTP with dedicated worker pools; `FakeProvider` latency 100 ms. Recorded 2026-12-14. No bulk backlog formed at 100 ms, so a repeat with a backlog is still to do (benchmarks.md §5).
- [x] Scenario B (**control**): same load with a single shared worker pool, to show the isolation effect. Recorded 2026-12-14; it showed no difference to A, for the same reason.
- [x] Scenario C: API latency (p50/p95/p99) at increasing request rates. Recorded 2026-12-14 at 10 to 50 requests/s (the capped stack's ceiling), not at the tiers of 500 to 10,000 users.
- [x] Scenario D: fault runs (Redis stop, worker kill, 20% transient failures). Recorded 2026-12-15, three runs per fault (`--scenario d`, `bench_stack.py --fault`, `--transient-rate`).
- [x] Measure: API p50/p95/p99, OTP queue wait, OTP delivery latency, bulk throughput, failed and retried jobs, duplicate count, CPU and memory (`docker stats`). Locust and `load_tests/measure.py`; CPU and memory as one sample per run.
- [x] Record in `documentation/benchmarks.md`: hardware, config, commands, raw numbers (median of ≥ 3 runs per scenario), and analysis of any missed target. Done 2026-12-15 for scenarios 0, A, B, C and D, with a 60% CPU cap (user decision 2026-12-14).

**6.4 API documentation**
- [ ] Polish drf-spectacular output: descriptions, examples, auth scheme, error envelope.
- [ ] `README.md`: overview, architecture diagram, quick start, API usage, design decisions, **measured** results. Written 2026-12-15 (README first, user decision); all links and anchors checked; the quick start was not yet run end to end on a clean machine; waiting for the user's review before the tick.

**6.5 CI/CD** — `.github/workflows/ci.yml`
- [ ] On every push and pull request:
  1. install dependencies;
  2. Ruff lint and format check;
  3. `makemigrations --check` and `spectacular --fail-on-warn`;
  4. Docker build.
- [ ] On `main` tag: build and push the image; deploy step for the chosen target.

**6.6 Cloud deployment** (choice per [prd.md §13](prd.md#13-open-questions) Q3; ask before creating AWS resources)
- [ ] Provision the target (default: EC2 + Compose; alternative: ECS Fargate + RDS + ElastiCache).
- [ ] Secrets in AWS SSM Parameter Store / Secrets Manager; IAM role for SES.
- [ ] Domain identity with DKIM, SPF and DMARC; request SES production access.
- [ ] HTTPS via a reverse proxy or load balancer; `/metrics`, `/admin/` and Flower not public.

### Acceptance criteria

1. `docker compose up` on a clean machine brings the full stack to healthy.
2. CI is green on a PR and fails if lint fails, a migration is missing or the Docker build fails.
3. `documentation/benchmarks.md` contains scenarios 0 and A–D with real numbers. Targets met **or** misses explained.
   *Evidence:* ✅ 2026-12-15: [benchmarks.md](benchmarks.md) has 39 counted runs. NFR-P2 and NFR-P3 met; NFR-P1 and NFR-P4 missed and explained (§6); NFR-P5 not measured directly and listed as open (§4.7, §7).
4. The deployed instance sends a real email through SES and records `DELIVERED`.
5. The README's resume-style claims each link to a phase acceptance check or a benchmark entry.

### Out of scope

Everything in [prd.md §12](prd.md#12-future-scope-not-planned).

### What this phase demonstrates

Production engineering: containers, CI/CD, controlled performance experiments and honest reporting.

---

## Claim → evidence checklist

From the overview §8: *"We will only retain claims corresponding to features actually implemented and tested."*

| Resume claim | Evidence required before claiming |
|---|---|
| Centralized async platform for OTPs and transactional email | Phase 2 + 3 acceptance |
| Dedicated Celery worker pools isolate OTP from bulk | Benchmark scenarios 0 vs A vs B with OTP p95 queue wait |
| Secure OTP with `secrets`, Redis TTL storage, rate limiting | Phase 3 acceptance 1–6 |
| Transactional outbox, idempotency, backoff, dead-letter queue | Phase 4 acceptance 1–7 + scenario D results |
| SES delivery with webhook bounce/delivery tracking | Phase 5 acceptance 1–3 on a real SES account |
| Docker, performance benchmarking | CI badge, `documentation/benchmarks.md` |
| Any number (latency, throughput, duplicate rate) | A dated run in `documentation/benchmarks.md` |
