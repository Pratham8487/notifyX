# NotifyX — Architecture

| | |
|---|---|
| **Status** | Draft v1.0 |
| **Last updated** | 2026-12-09 |
| **Related docs** | [prd.md](prd.md) · [rules.md](rules.md) · [phases.md](phases.md) · [NotifyX_Project_Overview.md](NotifyX_Project_Overview.md) |

This document describes **how NotifyX works**: components, request flows, data model, queue topology, reliability and security design, folder structure and tech stack. The *why* behind each major choice is summarized in §15 (decision log).

---

## 1. Architecture principles

1. **PostgreSQL is the source of truth.** Notification status lives in the database, never in Celery result backends or Redis.
2. **The API never waits for the provider.** It validates, persists and acknowledges; workers deliver.
3. **Isolation by capacity, not just priority.** OTPs get their own queue *and* their own worker pool.
4. **Nothing accepted is lost.** Transactional outbox + late acknowledgement + dead-letter store.
5. **At-least-once, honestly.** Processing is idempotent; duplicates are minimized and measured, never claimed impossible.
6. **Secrets never travel in plaintext.** OTP codes are hashed for verification and encrypted for delivery; broker messages carry IDs only.
7. **Thin edges, rich services.** Views, serializers and tasks orchestrate; business logic lives in `services.py`.

## 2. Tech stack

Exact versions are pinned in `requirements/*.txt` when a package is first added (see [rules.md §3](rules.md#3-tech-stack-use-and-avoid)).

| Layer | Technology | Version | Purpose |
|---|---|---|---|
| Language | Python | 3.14 *(installed)* | — |
| Web framework | Django | 6.0.x *(installed 6.0.1)* | ORM, admin, migrations, settings |
| REST API | Django REST Framework | 3.18.x *(installed)* | Serializers, auth, throttling, views |
| Database | PostgreSQL | 17 | Notifications, templates, attempts, outbox, provider events |
| DB driver | psycopg 3 | 3.3.x *(installed)* | PostgreSQL adapter |
| Broker | Redis | 7.4+ | Celery broker (db 0) |
| Cache / OTP store | Redis | same instance | Throttling (db 1), OTP challenges (db 2) |
| Task queue | Celery | 5.7.x *(installed)* | Asynchronous delivery, retries, beat |
| Redis client | redis-py | 8.x *(installed)* | OTP store, rate limits, Lua scripts |
| Email templates | Jinja2 (`SandboxedEnvironment`) | 3.1.x | Rendering client-supplied templates safely |
| Email provider | Amazon SES v2 via boto3 | latest 1.x | Production delivery, event publishing |
| Provider events | Amazon SNS → HTTPS webhook | — | Delivery, bounce, complaint events |
| Dev mail server | Mailpit | latest | SMTP sink with web UI for local development |
| Crypto | `secrets`, `hmac`, `hashlib` (stdlib); `cryptography` (Fernet, X.509) | — | OTP generation/hashing/encryption, SNS signature checks |
| Config | python-decouple | pin *(installed)* | Environment variables |
| API docs | drf-spectacular | — | OpenAPI 3 schema + Swagger UI |
| Logging | structlog | — | Structured JSON logs with redaction |
| Metrics | prometheus_client, django-prometheus, celery-exporter | — | API, worker, queue metrics |
| Dashboards | Prometheus + Grafana | — | Scraping and visualization |
| WSGI server | gunicorn | — | Production HTTP server |
| Load testing | Locust | — | Latency, throughput and isolation experiments |
| Lint / format | ruff | — | Linting and formatting |
| Containers | Docker, Docker Compose | — | Local stack and deployment |
| CI/CD | GitHub Actions | — | Lint, migration check, Docker build, deploy |

## 3. System context

```mermaid
flowchart TD
    subgraph CLIENTS["Client applications"]
        C1["E-commerce"]
        C2["Auth service"]
        C3["SaaS app"]
        C4["Marketing app"]
    end

    API["API · Django + DRF on gunicorn<br/>API-key auth · validation · throttling"]
    PG[("PostgreSQL<br/>notifications · templates · attempts<br/>outbox · provider events · dead letters")]
    RC[("Redis db 1 / db 2<br/>throttle counters · OTP challenges")]
    RB[("Redis db 0<br/>Celery broker")]
    RELAY["Outbox relay<br/>manage.py run_outbox_relay"]
    BEAT["Celery beat<br/>maintenance schedule"]
    WO["worker-otp<br/>queue: otp"]
    WB["worker-bulk<br/>queues: bulk, maintenance"]
    PROV["Email provider<br/>Amazon SES · SMTP · fake"]
    SNS["Amazon SNS<br/>SES event publishing"]
    MON["Prometheus → Grafana"]

    CLIENTS -->|"HTTPS · Api-Key"| API
    API -->|"notification + outbox event<br/>in one transaction"| PG
    API -->|"OTP hash · encrypted code<br/>rate limits"| RC
    API -. "on_commit fast path" .-> RB
    RELAY -->|"claim unpublished events<br/>FOR UPDATE SKIP LOCKED"| PG
    RELAY -->|"publish task"| RB
    BEAT --> RB
    RB --> WO
    RB --> WB
    WO -->|"read encrypted code"| RC
    WO --> PG
    WB --> PG
    WO --> PROV
    WB --> PROV
    PROV --> SNS
    SNS -->|"POST /api/v1/webhooks/email/"| API
    MON -. "scrape /metrics" .-> API
    MON -. scrape .-> WO
    MON -. scrape .-> WB
```

## 4. Runtime components

| Process | Command | Responsibility | Scales by |
|---|---|---|---|
| **api** | `gunicorn config.wsgi:application` | Auth, validation, throttling, persistence, OTP challenge creation, webhooks, analytics | gunicorn workers / replicas |
| **worker-otp** | `celery -A config worker -Q otp -n otp@%h --prefetch-multiplier=1` | Sends OTP emails only | `--concurrency`, replicas |
| **worker-bulk** | `celery -A config worker -Q bulk,maintenance -n bulk@%h` | Sends all other emails; runs maintenance tasks | `--concurrency`, replicas |
| **outbox-relay** | `python manage.py run_outbox_relay` | Publishes unpublished outbox events to the broker | Replicas (safe via `SKIP LOCKED`) |
| **beat** | `celery -A config beat` | Schedules maintenance tasks | Exactly **one** instance |
| **postgres** | — | Source of truth | Vertical; read replica for analytics later |
| **redis** | — | Broker, throttling, OTP store | Vertical; separate instances later |
| **mailpit** *(dev only)* | — | Local SMTP sink and inbox UI | — |
| **prometheus / grafana / celery-exporter** | — | Metrics and dashboards | — |

> **Windows note:** Celery's default prefork pool does not support Windows. Run workers, beat and the relay in Docker. For quick native debugging only, use `--pool=solo`.

## 5. Request flows

### 5.1 Standard notification (receipt, newsletter, password reset)

The flow as built: Phase 2 added the queue, Phase 3 the throttling, Phase 4 the outbox event, the relay, the attempt row and the `Idempotency-Key`.

```mermaid
sequenceDiagram
    autonumber
    participant App as Client app
    participant API as API (DRF)
    participant DB as PostgreSQL
    participant Broker as Redis broker
    participant Relay as Outbox relay
    participant W as worker-bulk
    participant P as Email provider

    App->>API: POST /api/v1/notifications/ (Api-Key, optional Idempotency-Key)
    API->>API: authenticate · throttle · validate · test-render template
    API->>DB: BEGIN · INSERT notification PENDING · INSERT outbox_event · COMMIT
    opt on_commit fast path
        API->>DB: PENDING to QUEUED (first, so a fast worker never sees PENDING)
        API->>Broker: publish send_email(notification_id) to queue bulk
        API->>DB: mark outbox_event published
    end
    API-->>App: 202 Accepted (id, status)
    opt fast path failed (broker down)
        Relay->>DB: claim unpublished events FOR UPDATE SKIP LOCKED
        Relay->>DB: PENDING to QUEUED (no-op if already QUEUED)
        Relay->>Broker: publish send_email(notification_id)
        Relay->>DB: mark published
    end
    Broker->>W: deliver task (IDs only)
    W->>DB: lock row · QUEUED to PROCESSING · INSERT attempt · COMMIT
    W->>W: render pinned template version (sandboxed Jinja2)
    W->>P: send (no DB transaction open)
    P-->>W: accepted · provider_message_id
    W->>DB: PROCESSING to SENT · store provider_message_id · close attempt
```

### 5.2 OTP send and verify

```mermaid
sequenceDiagram
    autonumber
    participant App as Auth service
    participant API as API (DRF)
    participant R as Redis (OTP db)
    participant DB as PostgreSQL
    participant Broker as Redis broker
    participant W as worker-otp
    participant P as Email provider

    App->>API: POST /api/v1/otp/send/ (recipient, purpose)
    API->>R: cooldown SET NX EX · hourly counter INCR
    API->>API: code = secrets.randbelow(10**6) zero-padded · challenge_id = uuid4
    API->>R: Lua script · invalidate previous challenge · SET challenge hash with HMAC(code) · SET Fernet(code) delivery key · TTL on all
    API->>DB: INSERT notification kind OTP (no code in context) + outbox_event (queue otp)
    API->>Broker: on_commit publish send_otp_email(notification_id)
    API-->>App: 202 Accepted (challenge_id, notification_id, expires_at)
    Broker->>W: task (IDs only)
    W->>R: GET delivery key
    alt key missing (expired or superseded)
        W->>DB: to CANCELLED
    else key present
        W->>W: decrypt · render OTP template
        W->>P: send
        W->>R: DEL delivery key
        W->>DB: to SENT
    end
    Note over App,API: Later — the user types the code
    App->>API: POST /api/v1/otp/verify/ (challenge_id, code)
    API->>R: Lua script · if exists HINCRBY attempts · return attempts and code hash
    API->>API: hmac.compare_digest(HMAC(input), stored hash)
    API->>R: on match DEL challenge (success only if DEL returned 1)
    API-->>App: 200 verified true · or 400 otp_invalid / otp_expired / otp_attempts_exceeded
```

Key properties:

- **Single use under concurrency:** two simultaneous correct submissions race on `DEL`; only the caller whose `DEL` returns `1` succeeds.
- **Attempt limit under concurrency:** `HINCRBY` is atomic, so parallel guesses can't exceed the limit.
- **No delivery after expiry:** the delivery key shares the challenge TTL; if it's gone, the worker cancels instead of sending.
- **Redis down on OTP send → `503`.** OTP state lives in Redis, so the outbox can't save it; the client retries (which also issues a fresh code).

### 5.3 Retries, failures and dead letters

```mermaid
flowchart TD
    S["Worker receives task"] --> L{"Row is QUEUED,<br/>or PROCESSING past lease?"}
    L -- no --> X["No-op: already handled<br/>(idempotent)"]
    L -- yes --> PR["to PROCESSING<br/>INSERT attempt"]
    PR --> OTP{"OTP and code<br/>expired / superseded?"}
    OTP -- yes --> C["to CANCELLED"]
    OTP -- no --> SEND["provider.send()"]
    SEND -- accepted --> SENT["to SENT<br/>store provider_message_id"]
    SEND -- TransientProviderError --> R{"Retries left?<br/>(OTP: and before expiry)"}
    R -- yes --> Q["to QUEUED<br/>self.retry(countdown = backoff + jitter)"]
    Q --> S
    R -- no --> DL1["to FAILED<br/>DeadLetter: retries_exhausted"]
    SEND -- PermanentProviderError --> F["to FAILED<br/>no retry, no dead letter"]
    SEND -- unexpected exception --> DL2["to FAILED<br/>DeadLetter: unhandled_exception"]
    DL1 --> RP["Operator: replay_dead_letters<br/>to PENDING + new outbox event"]
    DL2 --> RP
```

| Error class | Examples | Action |
|---|---|---|
| `TransientProviderError` | Throttling, provider 5xx, connection reset, timeout | Retry with backoff; dead-letter when exhausted |
| `PermanentProviderError` | Message rejected, invalid recipient, unverified sender | `FAILED` immediately; recorded in the attempt |
| Infrastructure transient | `django.db.OperationalError`, `redis.ConnectionError` | Retry like a transient provider error |
| Anything else | Bugs, unexpected data | `FAILED` + dead letter with error summary; **no blind retry** — bugs don't fix themselves |

**Retry policy**

| Kind | Max retries | Countdown | Cap | Extra rule |
|---|---|---|---|---|
| OTP | 3 | `1 s × 2^n` with full jitter | 10 s | Never retry past the OTP's expiry |
| Standard | 5 | `30 s × 2^n` with full jitter | 600 s | — |

`n` is the retry number, `0` for the first retry, so the longest waits are 30, 60, 120, 240 and 480 s for a standard email and 1, 2 and 4 s for an OTP. "Full jitter" means the wait is a random time between 0 and that ceiling. Retries are counted per run: a replayed dead letter gets a full set again.

The cap (600 s) must stay well below the Redis broker `visibility_timeout` (3600 s); otherwise the broker redelivers a message still waiting on its countdown, causing duplicates. Settings validation enforces this at startup.

**How a retry travels.** `deliver()` records the attempt, moves the row `PROCESSING → QUEUED` and returns the wait; the task then calls `self.retry(countdown=…)`. If the broker refuses that retry message (Redis down), the task writes an outbox event that becomes due after the same wait, and the relay publishes it later.

**Recovery (`recover_stale_processing`, every minute).** A `PROCESSING` row older than the 60 s lease lost its worker: it goes back to `QUEUED` with a new outbox event, or to `FAILED` plus a dead letter once its attempts are used up. A `QUEUED` row older than `STALE_QUEUED_SECONDS` (900 s) with no recent outbox event lost its task (a killed worker or a broker crash takes prefetched tasks with it; Redis hands them out again only after the visibility timeout): it gets a new outbox event. A task that shows up twice is a no-op, because the worker's claim is a conditional `UPDATE`.

### 5.4 Provider webhooks (delivery tracking)

```mermaid
sequenceDiagram
    autonumber
    participant SES as Amazon SES
    participant SNS as Amazon SNS
    participant API as API webhook view
    participant DB as PostgreSQL

    SES->>SNS: event (Delivery / Bounce / Complaint) with mail.messageId and tag notification_id
    SNS->>API: POST /api/v1/webhooks/email/
    API->>API: validate SigningCertURL host · verify signature · TopicArn in allowlist
    alt SubscriptionConfirmation
        API->>SNS: boto3 confirm_subscription(TopicArn, Token)
    else Notification
        API->>DB: INSERT provider_event ON CONFLICT (provider_event_id) DO NOTHING
        API->>DB: find notification by tag, else by provider_message_id
        API->>DB: apply transition only if allowed (never backwards)
    end
    API-->>SNS: 200 OK
```

- **Correlation:** every SES send carries an `EmailTags` entry `notification_id=<uuid>`. This correlates events even if the worker crashed after SES accepted the email but before `provider_message_id` was saved.
- **Response codes:** `200` once the event is stored (including duplicates); `403` for an invalid signature or unknown topic; `400` for malformed payloads; `500` on transient DB errors so SNS retries.

## 6. Notification state machine

```mermaid
stateDiagram-v2
    [*] --> PENDING: accepted (row + outbox event)
    PENDING --> QUEUED: about to be published
    PENDING --> CANCELLED: OTP superseded
    QUEUED --> PROCESSING: worker claimed
    QUEUED --> CANCELLED: OTP expired or superseded
    PROCESSING --> QUEUED: transient error, retry scheduled
    PROCESSING --> SENT: provider accepted
    PROCESSING --> FAILED: permanent error or retries exhausted
    PROCESSING --> CANCELLED: OTP expired before send
    SENT --> DELIVERED: Delivery event
    SENT --> BOUNCED: permanent Bounce event
    DELIVERED --> BOUNCED: late permanent Bounce
    FAILED --> PENDING: operator replay
    DELIVERED --> [*]
    BOUNCED --> [*]
    CANCELLED --> [*]
```

| From | To | Trigger | Actor |
|---|---|---|---|
| — | `PENDING` | Request accepted | API |
| `PENDING` | `QUEUED` | Just before the task is published (a fast worker must never find the row `PENDING`) | API fast path / relay |
| `PENDING`, `QUEUED` | `CANCELLED` | New OTP for same recipient + purpose; client cancel (future) | API |
| `QUEUED` | `PROCESSING` | Worker claims the row | Worker |
| `PROCESSING` | `PROCESSING` | Lease expired (worker died); redelivered task reclaims | Worker |
| `PROCESSING` | `QUEUED` | Transient error, retry scheduled | Worker |
| `PROCESSING` | `SENT` | Provider accepted | Worker |
| `PROCESSING` | `FAILED` | Permanent error / retries exhausted / unexpected error | Worker |
| `QUEUED`, `PROCESSING` | `CANCELLED` | OTP delivery key expired or superseded | Worker |
| `SENT`, `PROCESSING` | `DELIVERED` | SES Delivery event (`PROCESSING` only if the worker crashed after acceptance) | Webhook |
| `SENT`, `DELIVERED`, `PROCESSING` | `BOUNCED` | SES permanent Bounce event | Webhook |
| `FAILED` | `PENDING` | Dead-letter replay (not for OTP) | Operator |

**Implementation rule:** every status change goes through one function, `apps.notifications.services.transition(notification_id, to, *, allowed_from, **fields)`, implemented as a conditional `UPDATE … WHERE id = %s AND status IN (allowed_from)`. Zero rows updated means the transition was not allowed (already handled, or out of order), and the caller treats it as a no-op. Timestamps are written with the database clock (`django.db.models.functions.Now()`), so latency maths never mixes host clocks.

## 7. Data model

```mermaid
erDiagram
    APIClient ||--o{ EmailTemplate : owns
    APIClient ||--o{ Notification : sends
    EmailTemplate ||--o{ Notification : "renders (pinned version)"
    Notification ||--o{ NotificationAttempt : has
    Notification ||--o{ OutboxEvent : "published via"
    Notification ||--o{ ProviderEvent : receives
    Notification ||--o| DeadLetter : "may have"
```

All tables have `created_at` / `updated_at`. Public IDs are UUIDs; `OutboxEvent` and `ProviderEvent` use `BigAutoField` for ordering.

### `APIClient` — `apps/clients`

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK |
| `name` | varchar(100) | Unique |
| `key_prefix` | char(8) | The 8 hex characters after `nx_` in the key (`nx_<prefix>_<secret>`); indexed lookup, not unique |
| `key_hash` | char(64) | SHA-256 of the full key (keys are 256-bit random, so a fast hash is appropriate) |
| `from_email` | email, blank (`""` when unset, not NULL) | Verified sender identity; empty falls back to `DEFAULT_FROM_EMAIL` |
| `is_active` | bool | Inactive → `401` |
| `last_used_at` | timestamptz, nullable | Updated at most once per minute |

### `EmailTemplate` — `apps/email_templates`

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK |
| `api_client` | FK → `APIClient`, nullable | `NULL` = system template (e.g. default OTP) |
| `name` | slug(100) | e.g. `order_receipt` |
| `version` | int | Starts at 1; increments on update |
| `subject` / `html_body` / `text_body` | text | Jinja2 source; at least one body |
| `is_active` | bool | Only the latest active version is used for new notifications |

Constraint: unique `(api_client, name, version)` with `nulls_distinct=False`. Rows are never edited after creation.

### `Notification` — `apps/notifications`

| Field | Type | Notes |
|---|---|---|
| `id` | UUID | PK, returned to clients |
| `api_client` | FK → `APIClient` | Tenant scope |
| `template` | FK → `EmailTemplate` | Pinned version |
| `kind` | enum `STANDARD` \| `OTP` | Decides the queue |
| `priority` | enum `HIGH` \| `NORMAL` \| `LOW` | Broker priority inside the bulk queue |
| `recipient` | email | Indexed with `api_client` |
| `context` | JSONB | ≤ 32 KB; **never contains OTP codes** |
| `status` | enum (§6) | Indexed with `api_client` |
| `otp_challenge_id` | UUID, nullable | OTP only (added in Phase 3) |
| `expires_at` | timestamptz, nullable | OTP only (added in Phase 3) |
| `idempotency_key` / `request_fingerprint` | varchar(255) / char(64), nullable | Unique `(api_client, idempotency_key)` when not null (added in Phase 4). The fingerprint is the SHA-256 of the validated request body; both are set together or not at all (check constraint) |
| `provider_message_id` | varchar(255), nullable | Unique when not null |
| `attempt_count` | int | — |
| `last_error_code` | varchar(100), blank (`""` when unset, not NULL) | Sanitized; no PII. The API returns `null` when empty |
| `queued_at`, `processing_started_at`, `sent_at`, `delivered_at`, `failed_at` | timestamptz, nullable | Latency metrics; set with DB clock by `services.transition()`. `delivered_at` is added in Phase 5 |

Indexes: `(api_client, created_at DESC)`, `(api_client, status, created_at DESC)`, `(api_client, kind, created_at DESC)` and `(api_client, recipient, created_at DESC)` (one per list filter), plus `(status, processing_started_at)` and `(status, queued_at)` for the recovery task. The `api_client` foreign key has no index of its own, because every composite index starts with it. Check constraints keep `status`, `kind` and `priority` within their enums.

### `NotificationAttempt`

| Field | Type | Notes |
|---|---|---|
| `notification` | FK | — |
| `attempt_number` | int | Unique with `notification`; the notification's `attempt_count` at the claim |
| `provider` | varchar(20) | `ses`, `smtp`, `fake`, `console` |
| `outcome` | enum `SUCCESS` \| `TRANSIENT_ERROR` \| `PERMANENT_ERROR` \| `UNHANDLED_ERROR` \| `CANCELLED`, or empty | Empty while the send runs, and for good if its worker died (then `error_code` is `lease_expired`). `CANCELLED`: an OTP that expired or was superseded, nothing sent |
| `provider_message_id` | varchar, nullable | — |
| `error_code` / `error_message` | varchar / text, blank | Sanitized: a short code and a fixed message; for an unexpected exception only its class name |
| `started_at` / `finished_at` / `duration_ms` | — | `duration_ms` is the provider call only |

The row is inserted in the claim's transaction and closed with the result, so an attempt whose worker died stays visible: that is how a possible duplicate send is traced.

### `OutboxEvent`

| Field | Type | Notes |
|---|---|---|
| `id` | bigint | PK, publish order |
| `event_type` | varchar | `notification.dispatch` |
| `aggregate_id` | UUID | Notification ID |
| `task_name` / `queue` / `priority` | varchar / varchar / int | Where to publish |
| `payload` | JSONB | **IDs only** |
| `available_at` | timestamptz | Not before this time: a retry's wait, the backoff after a failed publish, or a publisher's 30 s reservation |
| `published_at` | timestamptz, nullable | Partial index `WHERE published_at IS NULL` |
| `publish_attempts` / `last_error` | int / text | `last_error` is an exception class name |

Indexes: partial on `id` `WHERE published_at IS NULL` (the relay's query), partial on `published_at` `WHERE published_at IS NOT NULL` (pruning), and `aggregate_id`.

### `ProviderEvent` — `apps/providers`

| Field | Type | Notes |
|---|---|---|
| `id` | bigint | PK |
| `provider` | varchar | `ses` |
| `provider_event_id` | varchar | SNS `MessageId`; **unique** (dedupe) |
| `provider_message_id` | varchar | SES `mail.messageId`; indexed |
| `notification` | FK, nullable | Null if it can't be correlated |
| `event_type` | enum `DELIVERY` \| `BOUNCE` \| `COMPLAINT` \| `REJECT` \| `OTHER` | — |
| `bounce_type` | varchar, nullable | `Permanent` / `Transient` |
| `occurred_at` / `received_at` / `processed_at` | timestamptz | — |
| `raw_payload` | JSONB, nullable | Purged after 30 days |

### `DeadLetter`

| Field | Type | Notes |
|---|---|---|
| `notification` | OneToOne | — |
| `reason` | enum `RETRIES_EXHAUSTED` \| `UNHANDLED_EXCEPTION` | — |
| `last_error` | text | Sanitized summary: error code and fixed message |
| `replay_count` / `last_replayed_at` | int / timestamptz | The row stays after a replay, as history |

## 8. Redis design

**One Redis instance with three logical databases** (split into separate instances in production if needed):

| DB | Use | Notes |
|---|---|---|
| 0 | Celery broker | Kombu-managed keys |
| 1 | Django cache (`django.core.cache.backends.redis.RedisCache`) | Per-client API rate-limit counters (`throttle:{scope}:{client_id}:{window}`, fixed window, D18). Checks only: the fake provider's send counter `fake:sends` |
| 2 | OTP store | Keys below |

**Required server settings:** `maxmemory-policy noeviction` (evicting broker messages or OTP keys is data loss) and `appendonly yes` with `appendfsync everysec`.

**OTP keyspace (db 2).** `rh` = `HMAC-SHA256(OTP_HASH_SECRET, lowercase(email))` truncated to 32 hex chars, which keeps email addresses out of key names.

| Key | Type | TTL | Contents / purpose |
|---|---|---|---|
| `otp:ch:{challenge_id}` | hash | OTP TTL | `code_hash`, `client_id`, `purpose`, `rh`, `attempts`, `expires_at` |
| `otp:dl:{challenge_id}` | string | OTP TTL | Fernet token of the code — worker's delivery copy; deleted after send |
| `otp:active:{client_id}:{purpose}:{rh}` | string | OTP TTL | Current `challenge_id`; used to invalidate the previous challenge |
| `otp:cd:{client_id}:{rh}` | string | cooldown | Resend cooldown via `SET NX EX` |
| `otp:hr:{client_id}:{rh}:{yyyymmddhh}` | counter | 3600 s | Hourly send cap via `INCR` + `EXPIRE` |

`code_hash = HMAC-SHA256(OTP_HASH_SECRET, f"{challenge_id}:{code}")`. A plain SHA-256 of a six-digit code is reversible by brute force in milliseconds; the server-side secret prevents that if Redis data leaks.

## 9. Queue topology and Celery configuration

| Queue | Tasks | Consumer | Start concurrency | Prefetch |
|---|---|---|---|---|
| `otp` | `notifications.send_otp_email` | worker-otp | 4 | 1 |
| `bulk` | `notifications.send_email` | worker-bulk | 8 | 4 |
| `maintenance` | `notifications.recover_stale_processing`, `notifications.prune_outbox`, `providers.prune_raw_payloads` | worker-bulk | shared | — |

Routing is by **task name** in `CELERY_TASK_ROUTES`, defined once in `apps/notifications/routing.py`. Clients influence only the in-queue priority of `bulk` messages. Per the Celery docs, Redis emulates priorities with one list per priority step and treats **0 as the highest priority**. Checked against real Redis on 2026-12-08: `HIGH`, then `NORMAL`, then `LOW`, and the same priority keeps its publish order.

**Core Celery settings**

| Setting | Value | Why |
|---|---|---|
| `task_serializer` / `accept_content` | `json` / `["json"]` | Never pickle |
| `task_ignore_result` | `True` | Status lives in PostgreSQL |
| `task_acks_late` | `True` | Ack after completion → crash means redelivery, not loss |
| `task_reject_on_worker_lost` | `True` | Requeue if the child process dies |
| `task_publish_retry` | `False` | A POST never waits on a down broker (about 4 s on Windows, one connection attempt); the outbox relay publishes again (Phase 4) |
| `broker_transport_options.visibility_timeout` | `3600` | > max retry countdown (600 s) |
| `task_soft_time_limit` / `task_time_limit` | `25` / `30` s | Bound provider calls; also defines the `PROCESSING` lease (60 s) |
| `worker_send_task_events` / `task_send_sent_event` | `True` (from Phase 5) | Required by celery-exporter |
| `beat_schedule` | static, in settings (from Phase 4) | No database scheduler |
| `worker_redirect_stdouts` | `False` | Worker stdout stays stdout: `ConsoleProvider` output never becomes log records (rules §8) |

**Outbox relay loop.** Poll every `OUTBOX_POLL_INTERVAL_SECONDS` (default 1 s) when idle, or immediately again after a full batch:

1. Reserve, in one short transaction: `SELECT … FROM outbox_event WHERE published_at IS NULL AND available_at <= now() ORDER BY id LIMIT 100 FOR UPDATE SKIP LOCKED`, then move `available_at` 30 s ahead and count the attempt. The transaction ends before any network call (rules §5).
2. For each event, transition `PENDING → QUEUED` (a no-op if the fast path already did), then `app.send_task(task_name, args=[aggregate_id], queue=queue, priority=priority)`. An event whose notification is neither `PENDING` nor `QUEUED` any more (sent, cancelled) is marked published without a task.
3. On success, set `published_at`. On the first broker error, set that event's `available_at` with backoff (2, 4, 8 … 30 s), give the rest of the batch back, log, and let the loop wait 1, 2, 4 … 30 s before the next round.

The API's `on_commit` fast path reserves its own event the same way, so the fast path and the relay never publish the same event concurrently. After a broker error the API process skips the fast path for 5 s, so requests don't each wait for a dead broker. A crash *after* publishing but *before* marking publishes the event again once its reservation ends; worker idempotency absorbs that.

**Beat** (`celery -A config beat`, one instance) sends `notifications.recover_stale_processing` every 60 s (dropped if it waited more than 55 s) and `notifications.prune_outbox` daily at 03:30, which deletes events published more than 7 days ago.

## 10. API design

**Conventions**

- Base path `/api/v1/`; JSON only; UUID identifiers.
- Timestamps: ISO-8601 in IST (`Asia/Kolkata`), always with the offset, e.g. `2026-11-19T15:45:02.481+05:30`. A time sent without an offset (e.g. a list filter) is read as IST. (Decided 2026-11-26.)
- Request bodies may nest at most 32 levels of objects/arrays; deeper JSON gets `400 validation_error`.
- Auth header: `Authorization: Api-Key <key>` (except the webhook, which is authenticated by SNS signature).
- Pagination: cursor-based, `?cursor=…&page_size=` (default 50, max 200).
- Throttling headers: `429` responses carry `Retry-After`.

| Method | Endpoint | Purpose | Success | Phase |
|---|---|---|---|---|
| POST | `/api/v1/notifications/` | Send email | `202` | 1 |
| GET | `/api/v1/notifications/` | List notifications | `200` | 1 |
| GET | `/api/v1/notifications/{id}/` | Notification status and attempts | `200` | 1 |
| POST | `/api/v1/templates/` | Create template | `201` | 1 |
| GET | `/api/v1/templates/`, `/api/v1/templates/{name}/` | List / retrieve templates | `200` | 1 |
| PUT | `/api/v1/templates/{name}/` | Create a new version | `201` | 1 |
| POST | `/api/v1/otp/send/` | Generate and send OTP | `202` | 3 |
| POST | `/api/v1/otp/verify/` | Verify OTP | `200` | 3 |
| POST | `/api/v1/webhooks/email/` | Receive SES events via SNS | `200` | 5 |
| GET | `/api/v1/analytics/` | Statistics of the caller's notifications created in `created_after`..`created_before` (default the last 7 days, at most 31): counts by status and kind, sent and failed rates, avg and p95 queue wait and end-to-end time by kind, retries, dead letters. No delivery or bounce rates while SES is deferred | `200` | 5 |
| GET | `/health/live/`, `/health/ready/` | Liveness / readiness | `200` / `503` | 6 |
| GET | `/metrics` | Prometheus (internal network only) | `200` | 5 |
| GET | `/api/schema/`, `/api/docs/` | OpenAPI schema / Swagger UI; open without an API key (user decision 2026-12-04; production exposure decided in Phase 6) | `200` | 1 |

**Example — send notification**

```http
POST /api/v1/notifications/
Authorization: Api-Key nx_3f9a1c2e_...
Idempotency-Key: order-ORD-1001-receipt
Content-Type: application/json

{
  "recipient": "user@example.com",
  "template": "order_receipt",
  "priority": "normal",
  "context": { "customer_name": "John", "order_id": "ORD-1001", "amount": 2500 }
}
```

```json
HTTP/1.1 202 Accepted

{
  "id": "6f1c7a52-3b0e-4f6e-9d8a-1d2c3b4a5e6f",
  "status": "QUEUED",
  "kind": "STANDARD",
  "created_at": "2026-11-19T15:45:02.481+05:30"
}
```

**Error envelope (all errors)**

```json
{
  "error": {
    "code": "validation_error",
    "message": "Template variable 'order_id' is undefined.",
    "details": { "context": ["Missing variable: order_id"] },
    "request_id": "c0a8f1e2-..."
  }
}
```

| HTTP | `code` values |
|---|---|
| 400 | `validation_error`, `template_error`, `otp_invalid`, `otp_expired`, `otp_attempts_exceeded` |
| 401 | `authentication_failed` |
| 403 | `forbidden`, `invalid_signature` (webhook) |
| 404 | `not_found` |
| 409 | `idempotency_conflict` |
| 429 | `rate_limited` |
| 503 | `service_unavailable` |
| 500 | `internal_error` (no details leaked) |

## 11. Security architecture

| Concern | Design |
|---|---|
| Client auth | Random 256-bit keys formatted `nx_<prefix>_<secret>`; SHA-256 hash stored; constant-time comparison; shown once |
| Tenant isolation | Every queryset filtered by `request.auth` (the `APIClient`) through a shared base viewset; cross-tenant access returns `404` |
| OTP generation | `secrets.randbelow(10**6)`, zero-padded to six digits |
| OTP at rest | HMAC-SHA256 with `OTP_HASH_SECRET` for verification; Fernet (`OTP_ENCRYPTION_KEY`) for the worker's delivery copy; TTL on both |
| OTP in transit | Broker messages carry notification IDs only; the code is never in PostgreSQL or logs |
| Brute force | ≤ 5 attempts per challenge, resend cooldown, hourly cap, per-client throttles |
| Templates | Jinja2 `SandboxedEnvironment`, `autoescape=True` for HTML, `StrictUndefined` |
| Webhooks | SNS signature (SignatureVersion 1 and 2) verified with `cryptography`; `SigningCertURL` must be HTTPS on `sns.<region>.amazonaws.com`; certificates cached; `TopicArn` allowlist |
| Secrets | Environment variables via python-decouple; AWS credentials via IAM role / standard AWS chain, never in settings |
| Transport | HTTPS + HSTS in production (existing production settings block) |
| PII | Recipients masked in logs (`j***@example.com`); raw provider payloads purged after 30 days |

## 12. Folder and file structure

### 12.1 Target structure

The repository root is `notifyX/` (this folder, which contains `.git`).

```text
notifyX/                                   # repository root
├── documentation/
│   ├── NotifyX_Project_Overview.md        # source overview (read-only reference)
│   ├── prd.md                             # product requirements
│   ├── architecture.md                    # this document
│   ├── rules.md                           # engineering + AI rules
│   ├── phases.md                          # delivery plan and checklists
│   ├── memory.md                          # living project memory: status, snapshot, work log
│   ├── benchmarks.md                      # recorded load-test results (Phase 6)
│   └── ses-setup.md                       # SES identities, config set, SNS (Phase 5)
├── README.md                              # setup, usage, results (Phase 6)
├── manage.py
├── pyproject.toml                         # ruff configuration
├── .env.example                           # every setting, no real secrets
├── .gitignore
├── .pre-commit-config.yaml
├── Dockerfile                             # multi-stage, non-root; one image for the API (gunicorn) and the workers
├── .dockerignore                          # keeps .env, .venv, .git, docs and tests out of the image
├── docker-compose.yml                     # full local stack
├── requirements/
│   ├── base.txt                           # runtime deps, exact pins
│   ├── development.txt                    # -r base.txt + lint/load tools
│   └── production.txt                     # -r base.txt + gunicorn
├── config/                                # Django project package
│   ├── __init__.py                        # exposes celery_app
│   ├── celery.py                          # Celery app, autodiscovery
│   ├── gunicorn.py                        # gunicorn configuration of the api container (Phase 6)
│   ├── urls.py                            # /api/v1/, /health/, /metrics, /admin/
│   ├── wsgi.py
│   ├── asgi.py
│   └── settings/
│       ├── __init__.py
│       ├── base.py                        # shared settings, decouple config
│       ├── development.py
│       └── production.py                  # security hardening + validation
├── apps/
│   ├── __init__.py
│   ├── core/                              # shared building blocks (no models of its own beyond abstracts)
│   │   ├── models.py                      # TimeStampedModel, UUIDModel (abstract)
│   │   ├── exceptions.py                  # NotifyXError hierarchy + DRF exception handler
│   │   ├── logging.py                     # structlog: formatter (console or JSON), redaction processor, request and task context
│   │   ├── middleware.py                  # request-id middleware
│   │   ├── pagination.py                  # cursor pagination defaults
│   │   ├── viewsets.py                    # ClientScopedViewSet (tenant filtering)
│   │   ├── redis.py                       # Redis connection factories per db
│   │   ├── crypto.py                      # HMAC, Fernet, constant-time helpers
│   │   ├── validators.py                  # validate_recipient() and shared input validators
│   │   ├── parsers.py                     # SafeJSONParser (32-level nesting limit)
│   │   ├── serializers.py                 # APIModelSerializer (timestamps in IST)
│   │   ├── metrics.py                     # Prometheus metric definitions, recording functions, metrics server
│   │   └── views.py                       # health checks
│   ├── clients/
│   │   ├── models.py                      # APIClient
│   │   ├── authentication.py              # ApiKeyAuthentication
│   │   ├── services.py                    # create_client, rotate_key, deactivate
│   │   ├── throttles.py                   # per-client scoped throttles
│   │   ├── admin.py
│   │   └── management/commands/create_api_client.py
│   ├── email_templates/                   # "templates" renamed — see decision D11
│   │   ├── models.py                      # EmailTemplate (versioned)
│   │   ├── rendering.py                   # sandboxed Jinja2 environment, render_email(), validate_template()
│   │   ├── services.py                    # create_template, create_version, resolve
│   │   ├── serializers.py · views.py · urls.py · admin.py
│   │   └── migrations/                    # incl. data migration seeding system OTP template
│   ├── notifications/
│   │   ├── models.py                      # Notification, NotificationAttempt, OutboxEvent, DeadLetter
│   │   ├── enums.py                       # Status, Kind, Priority, transition table
│   │   ├── routing.py                     # queue names, task routes, priority mapping
│   │   ├── services.py                    # create/accept_notification, transition, deliver, recover_stale, replay_dead_letter
│   │   ├── outbox.py                      # enqueue_event, dispatch (fast path), relay_batch, prune
│   │   ├── tasks.py                       # send_email, send_otp_email, maintenance tasks
│   │   ├── retry.py                       # calculate_retry_delay(kind, retry_number)
│   │   ├── serializers.py · views.py · urls.py · filters.py · admin.py
│   │   └── management/commands/
│   │       ├── run_outbox_relay.py
│   │       └── replay_dead_letters.py
│   ├── otp/
│   │   ├── conf.py                        # startup check of the OTP settings
│   │   ├── store.py                       # Redis keyspace + Lua scripts (cooldown and hourly cap
│   │   │                                  #   are checked inside the issue script)
│   │   ├── services.py                    # send_otp, deliver_otp, verify_otp + pure helpers
│   │   │                                  #   generate_otp, hash_otp, verify_otp_hash, is_expired
│   │   └── serializers.py · views.py · urls.py
│   ├── providers/
│   │   ├── base.py                        # EmailProvider protocol, EmailMessage, SendResult, errors
│   │   ├── registry.py                    # get_provider() from EMAIL_PROVIDER
│   │   ├── console.py · smtp.py · ses.py · fake.py
│   │   ├── models.py                      # ProviderEvent
│   │   ├── sns.py                         # SNS signature verification
│   │   ├── ses_events.py                  # SES event parsing + status mapping
│   │   ├── services.py                    # record_event, apply_event
│   │   └── views.py · urls.py · admin.py
│   └── analytics/
│       ├── services.py                    # aggregate queries (counts, rates, percentiles)
│       └── serializers.py · views.py · urls.py
├── load_tests/
│   ├── locustfile.py                      # Phase 6 load scenarios 0, A–D
│   ├── isolation_check.py                 # Phase 2 isolation check (1,000 bulk + 10 OTP)
│   ├── reliability_check.py               # Phase 4 reliability checks (outage, crash, faults)
│   └── README.md
├── docker/
│   ├── entrypoint.sh
│   ├── redis/redis.conf                   # noeviction, AOF
│   ├── prometheus/prometheus.yml
│   └── grafana/provisioning/{datasources,dashboards}/
└── .github/workflows/ci.yml               # lint, migrations, Docker build
```

Each app's `apps.py` uses `name = "apps.<app>"` and a short `label` (e.g. `label = "notifications"`).

### 12.2 Current state → target

The current scaffold (as of 2026-11-19):

```text
notifyX/                       # repo root
├── .gitignore
├── documentation/             # overview + these planning docs
└── notifyX/                   # Django project dir
    ├── manage.py, requirements.txt, .env, .env.example, venv/
    ├── notifyX/               # settings.py, urls.py, wsgi.py, asgi.py
    └── notifications/         # stub app (index view, app_name "myapp")
```

Migration (first task of Phase 1):

1. Move `manage.py`, `.env.example` and the app code up to the repo root; recreate the virtualenv as `.venv/` at the root (it's gitignored). Move `.env` by hand; never commit it.
2. Rename the inner `notifyX/notifyX/` package to `config/` and update `ROOT_URLCONF`, `WSGI_APPLICATION` and `DJANGO_SETTINGS_MODULE`.
3. Split `settings.py` into `config/settings/{base,development,test,production}.py`. Keep the existing production validation and security block in `production.py`. Select the module with `DJANGO_SETTINGS_MODULE`, which replaces `DJANGO_ENV`.
4. Move `notifications/` to `apps/notifications/`; drop the stub view; replace `api/notifications/` with `/api/v1/notifications/`.
5. Replace `requirements.txt` with `requirements/{base,development,production}.txt`; pin `psycopg` and `python-decouple`; remove `channels` (no WebSockets in scope).
6. Add `load_tests/`.

## 13. Configuration

All settings are read in `config/settings/*` via python-decouple, never elsewhere. `.env.example` lists every variable.

| Variable | Default (dev) | Purpose |
|---|---|---|
| `DJANGO_SETTINGS_MODULE` | `config.settings.development` | Settings module |
| `SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | — | Django core (existing) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | — | Database (existing) |
| `DB_CONN_MAX_AGE`, `DB_CONN_HEALTH_CHECKS` | `600`, `True` | Connection reuse (existing) |
| `CELERY_BROKER_URL` | `redis://localhost:6379/0` | Broker |
| `REDIS_CACHE_URL` | `redis://localhost:6379/1` | Throttling cache |
| `REDIS_OTP_URL` | `redis://localhost:6379/2` | OTP store |
| `REDIS_RETRY_ATTEMPTS` | `1` | Retries after a failed Redis connection (`apps/core/redis.py`); timeouts are never retried. Kept low so a request fails fast with `503` (Phase 3) |
| `REDIS_DOWN_PAUSE_SECONDS` | `5` | After a failed connection or timeout a process does not try that Redis server for this long; a background thread pings it once per pause and ends the pause when it answers (`apps/core/redis.py`): rate limiter allows, OTP endpoints answer `503` at once, the outbox fast path leaves new emails to the relay. `0` = off (Phase 6) |
| `THROTTLE_RATE_NOTIFICATIONS`, `THROTTLE_RATE_TEMPLATES`, `THROTTLE_RATE_OTP_SEND`, `THROTTLE_RATE_OTP_VERIFY`, `THROTTLE_RATE_ANALYTICS` | `6000/min`, `300/min`, `600/min`, `1200/min`, `120/min` | Per-client API rate limits by endpoint group, `<count>/<s\|min\|hour\|day>` (Phase 3; analytics Phase 5) |
| `EMAIL_PROVIDER` | `smtp` | `console` \| `smtp` \| `fake`; `ses` is deferred (phases.md task 4.5, user decision 2026-12-10) and raises `ImproperlyConfigured`; production accepts only `smtp` or `ses` |
| `DEFAULT_FROM_EMAIL` | `no-reply@notifyx.local` | Fallback sender |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_USE_TLS` | `localhost`, `1025`, —, —, `False` | One system-wide SMTP account; Mailpit in dev |
| `SMTP_TIMEOUT_SECONDS` | `10` | Per socket wait (connect, each reply); rules §7.4 |
| `AWS_REGION`, `SES_CONFIGURATION_SET` | `ap-south-1`, — | SES (credentials via the AWS chain). Not read by any code while SES is deferred |
| `SNS_ALLOWED_TOPIC_ARNS` | — | Webhook topic allowlist (CSV) |
| `OTP_HASH_SECRET` | derived in development | HMAC key, at least 32 characters. Required in production; development derives it from `SECRET_KEY` when empty (D17) |
| `OTP_ENCRYPTION_KEY` | derived in development | Fernet key, different from `OTP_HASH_SECRET`. Required in production; development derives it from `SECRET_KEY` when empty (D17) |
| `OTP_TTL_SECONDS`, `OTP_MAX_ATTEMPTS` | `300`, `5` | OTP policy |
| `OTP_RESEND_COOLDOWN_SECONDS`, `OTP_MAX_SENDS_PER_HOUR` | `60`, `5` | OTP rate limits |
| `OTP_PURPOSES` | `login,password_reset,email_verification` | Allowed `purpose` values (FR-4.11) |
| `EMAIL_MAX_RETRIES`, `OTP_MAX_RETRIES`, `RETRY_BACKOFF_MAX_SECONDS` | `5`, `3`, `600` | Retry policy (§5.3); the cap must stay below the broker's visibility timeout |
| `STALE_QUEUED_SECONDS` | `900` | A `QUEUED` row no worker picked up for this long gets its task published again; must exceed `RETRY_BACKOFF_MAX_SECONDS` |
| `OUTBOX_POLL_INTERVAL_SECONDS`, `OUTBOX_BATCH_SIZE` | `1`, `100` | Relay |
| `WORKER_OTP_CONCURRENCY`, `WORKER_BULK_CONCURRENCY` | `4`, `8` | Processes per worker container; read by `docker-compose.yml`, not Django |
| `WORKER_EMAIL_PROVIDER` | `smtp` | Provider of the worker containers (`fake` for the isolation check); read by `docker-compose.yml` |
| `WORKER_SMTP_HOST`, `WORKER_SMTP_PORT`, `WORKER_SMTP_USE_TLS`, `WORKER_SMTP_USER`, `WORKER_SMTP_PASSWORD` | `mailpit`, `1025`, `False`, —, — | SMTP account of the worker containers (they send every email); set them for a real account such as Gmail; read by `docker-compose.yml` |
| `FAKE_PROVIDER_LATENCY_MS`, `FAKE_PROVIDER_TRANSIENT_RATE`, `FAKE_PROVIDER_PERMANENT_RATE` | `100`, `0`, `0` | Fault injection: time per send, and the share (0 to 1) of sends failing with a transient or permanent error |
| `FAKE_PROVIDER_MODE` | — | `timeout` (every send times out) or `accept_then_timeout` (a notification's first send is accepted, then reported as a timeout, so the retry sends it twice) |
| `FAKE_PROVIDER_RECORD_IN_REDIS` | `False` | Count the fake provider's sends in Redis db 1 (hash `fake:sends`) instead of in memory; always on in the compose workers |
| `LOG_LEVEL`, `LOG_FORMAT` | `INFO`, `console` | Level of NotifyX's own loggers; `LOG_FORMAT` is `console` (readable `key=value` lines) or `json` (one object per line; the default in `production.py`) |
| `PROMETHEUS_MULTIPROC_DIR` | — (`/tmp/prometheus` in compose) | Turns on prometheus_client's multiprocess mode; read from the process environment by prometheus_client itself, not from `.env`. Set only in the containers |
| `METRICS_PORT` | `0` (`9100` in compose) | Port on which a worker or the outbox relay serves its metrics inside the compose network; `0` = off. The API always serves `/metrics` |
| `GRAFANA_PORT`, `GRAFANA_ADMIN_PASSWORD` | `3030`, `admin` | Host port (127.0.0.1 only) and admin password of the local Grafana; read by `docker-compose.yml` |

## 14. Observability

**Logs** (`apps/core/logging.py`): structlog renders one JSON object per line (`LOG_FORMAT=json`, the production default) or a readable `key=value` line (`console`). Every line of the `apps.*` loggers carries `timestamp` (UTC), `level`, `logger` and `event`, plus the bound context: `request_id` and `client_id` in the API (request-ID middleware, API-key authentication), and `task_id`, `task`, `queue`, `task_retries` and `notification_id` in a worker (Celery `task_prerun`/`task_postrun`). `logging.getLogger()` call sites go through the same processor chain as `structlog.get_logger()` (structlog's `ProcessorFormatter`). A redaction processor masks fields whose name looks secret (`code`, `otp`, `context`, `authorization`, `api_key`, `*_token`, `*_secret`, `*_password`, `*_key`, email bodies), any value that is exactly six digits, and every email address (`j***@example.com`), as a safety net (see [rules.md §8](rules.md#8-logging-rules)).

**Metrics** (prefix `notifyx_`):

| Metric | Type | Labels |
|---|---|---|
| `notifyx_notifications_created_total` | counter | `kind`, `priority` |
| `notifyx_email_send_total` | counter | `kind`, `provider`, `outcome` |
| `notifyx_email_send_duration_seconds` | histogram | `provider` |
| `notifyx_queue_wait_seconds` | histogram | `queue` — the key OTP isolation metric |
| `notifyx_end_to_end_seconds` | histogram | `kind` (created → sent) |
| `notifyx_retries_total` / `notifyx_dead_letters_total` | counter | `kind`, `reason` |
| `notifyx_outbox_unpublished` / `notifyx_outbox_lag_seconds` | gauge | — |
| `notifyx_provider_events_total` | counter | `event_type` (deferred with SES) |
| `notifyx_otp_verifications_total` | counter | `result` |
| HTTP request metrics | — | from django-prometheus |
| `notifyx_queue_length` | gauge | `queue`: task messages waiting, all priorities together (measured by the outbox relay every 5 s) |
| `celery_task_*`, `celery_worker_*` etc. | — | from celery-exporter. Its `celery_queue_length` reads only a queue's first Redis list, so it misses the `NORMAL` and `LOW` priority messages of `bulk`; use `notifyx_queue_length` |

gunicorn and Celery prefork both run multiple processes, so `prometheus_client` runs in **multiprocess mode** (`PROMETHEUS_MULTIPROC_DIR`) in the containers. Each worker container and the outbox relay serve their metrics on `METRICS_PORT` (9100, compose network only); the API serves `/metrics` through django-prometheus. Every series a process will use is created at 0 when it starts (`metrics.initialize()`), so `rate()` sees the first events too. Prometheus (port 9090), Grafana (port `GRAFANA_PORT`, 3030) and celery-exporter are compose services in the profile `monitoring` (`docker compose --profile monitoring up -d`), published on `127.0.0.1` only; Prometheus reads the API at `host.docker.internal:8001`, which `development.py` allows as a host name; the "NotifyX Overview" dashboard is provisioned from `docker/grafana/`.

**Grafana dashboard panels:** OTP vs bulk queue wait (p50/p95/p99) · queue lengths · send rate by outcome · retries and dead letters · outbox lag · delivery/bounce/complaint rates · API latency and error rate.

## 15. Decision log

| # | Decision | Rationale | Alternative rejected |
|---|---|---|---|
| D1 | DRF is the only web framework | Overview requirement; one stack to master | FastAPI side-service |
| D2 | Separate OTP and bulk worker pools | Guarantees OTP capacity; Redis priorities are approximate | Single pool with message priorities |
| D3 | Transactional outbox + `on_commit` fast path + `SKIP LOCKED` relay | No lost notifications, and low latency in the normal case | Publish-only `on_commit` (loses events on broker failure) |
| D4 | At-least-once + idempotent workers; no exactly-once claims | Providers can't guarantee exactly-once | — |
| D5 | PostgreSQL holds status; no Celery result backend | One source of truth; queryable | `django-celery-results` |
| D6 | OTP hash (HMAC) + encrypted delivery copy in Redis; IDs-only broker payloads | Code never in plaintext anywhere; TTL enforces "no delivery after expiry" | Code in task args or in PostgreSQL |
| D7 | Jinja2 sandbox; templates stored in DB, versioned and immutable | Client-supplied templates must be safe; notifications reproducible | Django template engine; mutable templates |
| D8 | Application-level dead-letter store in PostgreSQL | Redis has no native DLQ; DB makes it queryable and replayable | Dedicated Redis DLQ queue |
| D9 | Provider abstraction with transient/permanent error classes | Retry logic independent of provider; easy fakes | Provider-specific logic in tasks |
| D10 | SHA-256-hashed, prefix-indexed API keys | Keys are high-entropy, so a slow hash adds nothing | Plaintext keys; DRF `TokenAuthentication` (user-bound) |
| D11 | App label `email_templates` instead of the overview's `templates` | Avoids confusion with Django's `templates/` directories and template loaders | `apps/templates/` |
| D12 | SES `notification_id` message tag for webhook correlation | Correlates events even if the worker crashed before saving the message ID | Message ID only |
| D13 | Retry and DLQ ownership in Celery; botocore retries disabled (`total_max_attempts=1`: one attempt in total) | One visible retry layer; attempt counts stay accurate | Stacked botocore + Celery retries |
| D14 | Celery over Django 6's built-in `django.tasks` | `django.tasks` ships no production worker backend; Celery provides routing, retries and beat | `django.tasks` |
| D15 | Withdrawn on 2026-12-08 (user decision): no permanent test suite | — | — |
| D16 | API timestamps in IST (`+05:30`, always with the offset), pinned by `apps.core.serializers.APIModelSerializer` (user decision, 2026-11-26) | The project and its users are in India; the offset keeps every value unambiguous | UTC with `Z` |
| D17 | Development derives `OTP_HASH_SECRET` and `OTP_ENCRYPTION_KEY` from `SECRET_KEY` (HMAC-SHA256, a separate label each) when `.env` leaves them empty; production has no fallback and refuses to start (`OtpConfig.ready()`) (user decision, 2026-12-09) | A fresh checkout works, and the API and the Docker workers (same `.env`) always share the keys | Required keys in every environment |
| D18 | Per-client rate limits are a DRF throttle (`apps.clients.throttles.ClientRateThrottle`, one scope per endpoint group) counting a fixed window with redis-py (`INCR` + `EXPIRE NX`, one atomic round trip) in Redis db 1; if that Redis is down, requests are allowed and a WARNING is logged (user decision, 2026-12-09) | O(1) memory and atomic under parallel requests; a rate limiter must not take the API down (OTP endpoints answer 503 anyway). Trade-off: up to twice the rate across a window boundary | DRF's `ScopedRateThrottle` on Django's cache (a list of every request time, read then written) |
| D19 | System templates (e.g. `otp_default`) are usable by every client through `resolve()`, and a client's own template of the same name wins; `GET /api/v1/templates/` keeps listing only the client's own templates (user decision, 2026-12-09) | FR-3.6 without changing the existing template API's output | Listing system templates in the template API |
| D20 | Outbox publishers reserve events instead of holding a row lock while publishing: `FOR UPDATE SKIP LOCKED` in a short transaction that moves `available_at` 30 s ahead, then publish, then mark (user decision, 2026-12-10) | No network call inside a transaction (rules golden rule 7), and the fast path and the relay still never publish the same event at once. Trade-off: a publisher that dies between publishing and marking causes one more publish after 30 s, a no-op for the worker | Publishing while the row lock is held |
| D21 | `recover_stale_processing` also republishes lost tasks: a `QUEUED` row older than `STALE_QUEUED_SECONDS` (900 s) with no outbox event in that time gets a new one (user decision, 2026-12-10) | A broker crash or a killed worker loses tasks that Redis hands out again only after the 1 hour visibility timeout (seen in the Phase 4 Redis-outage run). Trade-off: under a backlog deeper than 15 minutes, one extra no-op task per waiting email per 15 minutes | Waiting for the broker's visibility timeout |
| D22 | `NotificationAttempt.outcome` also has `CANCELLED` and may be empty (user decision, 2026-12-10) | The row is written at the claim: an OTP cancelled after it needs an outcome, and an attempt whose worker died must stay visible as "unknown" | Writing the attempt only after the send |
| D23 | The recovery task dead-letters a send whose worker keeps dying, once its attempts are used up (`RETRIES_EXHAUSTED`, error `lease_expired`) (user decision, 2026-12-10) | A message that kills its worker must not loop for ever | Requeueing without a limit |
