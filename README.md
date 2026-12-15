# NotifyX

A notification service for client applications. Clients send transactional emails and
one-time passwords (OTP) through one HTTP API. NotifyX stores every request, sends it in the
background and tracks it until it is sent or has failed.

Built with Python 3.14, Django 6.0, Django REST Framework, Celery, Redis and PostgreSQL.

| | |
|---|---|
| Status | Phases 1 to 5 done; Phase 6 (production readiness) in progress ([phases.md](documentation/phases.md#progress)) |
| Email providers | SMTP (Mailpit locally, or any SMTP account), console, fake (for load tests) |
| Amazon SES | Planned, not built yet (deferred, see [Not built yet](#not-built-yet)) |

---

## Contents

- [Features](#features)
- [Architecture](#architecture)
- [Quick start](#quick-start)
- [API usage](#api-usage)
- [Design decisions](#design-decisions)
- [Measured results](#measured-results)
- [Claims and evidence](#claims-and-evidence)
- [Not built yet](#not-built-yet)
- [Documentation](#documentation)

---

## Features

- **Async sending.** `POST /api/v1/notifications/` stores the notification and answers `202`.
  The API never waits for the email provider.
- **Separate worker pools.** OTP emails have their own queue and workers, so a large bulk
  backlog does not delay them.
- **Secure OTP.** Codes come from `secrets`. Redis keeps only an HMAC of the code and an
  encrypted copy for the worker, both with a TTL. Attempts, resends and sends per hour are
  limited.
- **Reliability.** A transactional outbox, idempotency keys, retries with backoff, a
  dead-letter store with replay, and recovery of stuck notifications.
- **Versioned templates.** Jinja2 in a sandbox. Undefined variables are rejected.
- **Multi-tenant.** Every client has its own API key. A client never sees another
  client's data (`404`).
- **Observability.** Structured JSON logs, Prometheus metrics and a Grafana dashboard.

---

## Architecture

```mermaid
flowchart LR
    client[Client app] -->|Api-Key| api[API<br/>Django + DRF<br/>gunicorn]
    api -->|notification + outbox row,<br/>one transaction| pg[(PostgreSQL)]
    api -->|after commit| broker[(Redis<br/>broker)]
    api -->|OTP hash +<br/>encrypted copy| otpstore[(Redis<br/>OTP store)]
    relay[Outbox relay] -->|unpublished rows| pg
    relay -->|publish| broker
    broker -->|queue otp| wotp[worker-otp]
    broker -->|queue bulk| wbulk[worker-bulk]
    wotp --> provider[Email provider<br/>SMTP / fake]
    wbulk --> provider
    wotp --> pg
    wbulk --> pg
    beat[Celery beat] -->|queue maintenance| broker
    prom[Prometheus] -.->|/metrics| api
    prom -.-> wotp
    prom -.-> wbulk
    grafana[Grafana] -.-> prom
```

How a request flows:

1. The API checks the API key, renders the template once as a check, and saves the
   notification and an outbox row in one database transaction.
2. After the commit, the API publishes the task to Redis. If Redis is down, the outbox relay
   publishes it later.
3. A worker claims the notification, sends it and records the attempt. Transient errors are
   retried with backoff. When the retries run out, the notification goes to the dead-letter
   store.

Full design: [architecture.md](documentation/architecture.md).

---

## Quick start

Needs Docker Desktop (or Docker Engine with Compose).

**1. Create `.env`**

```bash
cp .env.example .env
```

Set at least `SECRET_KEY` and `POSTGRES_PASSWORD`. A secret key:

```bash
python -c "import secrets; print(secrets.token_urlsafe(50))"
```

In development the OTP secrets may stay empty: they are derived from `SECRET_KEY`.

**2. Start the databases and the local mail inbox**

```bash
docker compose up -d postgres redis mailpit
```

PostgreSQL uses host port 5432. Stop any other PostgreSQL on that port first.

**3. Run the migrations**

```bash
docker compose --profile migrate run --rm migrate
```

**4. Start the API and the background services**

```bash
docker compose up -d --build api worker-otp worker-bulk outbox-relay beat
```

**5. Create an API client**

```bash
docker compose run --rm api python manage.py create_api_client demo-shop
```

The key is printed once. NotifyX keeps only its hash. A lost key can be rotated in the
Django admin.

**6. Open**

| What | URL |
|---|---|
| API docs (Swagger UI) | http://localhost:8001/api/docs/ |
| OpenAPI schema | http://localhost:8001/api/schema/ |
| Mailpit inbox | http://localhost:8025 |

**Optional: monitoring**

```bash
docker compose --profile monitoring up -d
```

Grafana at http://localhost:3030 (dashboard "NotifyX Overview"), Prometheus at
http://localhost:9090.

> The API docs and `/metrics` are open without a key on the local stack. Their exposure in
> production is still to be decided (Phase 6).

---

## API usage

Every `/api/v1/` endpoint needs the header `Authorization: Api-Key <key>`.

```bash
export NX_KEY="<your key>"
export NX="http://localhost:8001/api/v1"
```

**Create a template**

```bash
curl -X POST "$NX/templates/" \
  -H "Authorization: Api-Key $NX_KEY" -H "Content-Type: application/json" \
  -d '{"name": "welcome", "subject": "Welcome, {{ name }}",
       "html_body": "<p>Hello {{ name }}</p>", "text_body": "Hello {{ name }}"}'
```

A `PUT` to `/templates/welcome/` creates a new version. Old notifications keep the version
they were sent with.

**Send a notification**

```bash
curl -X POST "$NX/notifications/" \
  -H "Authorization: Api-Key $NX_KEY" -H "Content-Type: application/json" \
  -H "Idempotency-Key: order-1001-welcome" \
  -d '{"recipient": "user@example.com", "template": "welcome",
       "priority": "NORMAL", "context": {"name": "Asha"}}'
```

Answers `202` with the notification's `id` and `status`. The same `Idempotency-Key` again
returns the first notification (`200`). The same key with a different body returns `409`.

**Check the status**

```bash
curl "$NX/notifications/<id>/" -H "Authorization: Api-Key $NX_KEY"
curl "$NX/notifications/?status=FAILED" -H "Authorization: Api-Key $NX_KEY"
```

Statuses: `PENDING`, `QUEUED`, `PROCESSING`, `SENT`, `FAILED`, `CANCELLED`
(`DELIVERED` and `BOUNCED` come with SES). The detail view lists every send attempt.
List filters: `status`, `kind`, `recipient`, `created_after`, `created_before`.

**Send and verify an OTP**

```bash
curl -X POST "$NX/otp/send/" \
  -H "Authorization: Api-Key $NX_KEY" -H "Content-Type: application/json" \
  -d '{"recipient": "user@example.com", "purpose": "login"}'

curl -X POST "$NX/otp/verify/" \
  -H "Authorization: Api-Key $NX_KEY" -H "Content-Type: application/json" \
  -d '{"challenge_id": "<challenge_id from send>", "code": "<code from the email>"}'
```

Purposes come from `OTP_PURPOSES` (default `login`, `password_reset`,
`email_verification`). A code works once. A new send replaces the old code.

**Analytics**

```bash
curl "$NX/analytics/" -H "Authorization: Api-Key $NX_KEY"
```

**Errors**

Every error has the same shape:

```json
{"error": {"code": "rate_limited", "message": "...", "details": {}, "request_id": "..."}}
```

The `request_id` links the response to the server log. Error codes include `not_found`,
`template_error`, `idempotency_conflict`, `rate_limited`, `service_unavailable`,
`otp_invalid`, `otp_expired` and `otp_attempts_exceeded`.

---

## Design decisions

| Decision | Why |
|---|---|
| Transactional outbox, with a direct publish after commit as the fast path | A notification is never saved without its task, even when Redis is down. The relay publishes what the fast path missed. |
| Dedicated `otp` and `bulk` queues, each with its own workers | Queue priority alone does not help when every worker is busy with bulk emails. Separate workers do. |
| At-least-once delivery with duplicate protection | Exactly-once is not possible with an external email provider. Workers claim each notification in the database, and idempotency keys stop duplicate requests. Rare duplicates are counted, not hidden. |
| OTP: HMAC in Redis, encrypted copy for the worker, TTL on both | The plain code is never stored in the database, the broker message or the logs. |
| Retries with exponential backoff, then a dead-letter store | Transient errors heal on their own. Permanent errors fail at once. Nothing stays stuck. |
| The API renders the template once before accepting | A broken template fails with `400` at once, not later in a worker. |
| Workers run in Docker | Celery's prefork pool does not run on Windows. |

The full decision log: [architecture.md §15](documentation/architecture.md#15-decision-log).

---

## Measured results

From [benchmarks.md](documentation/benchmarks.md): 39 counted runs on one laptop, every
container under a hard CPU limit (60% of 12 logical cores), the fake provider at 100 ms per
send unless stated. The limits of these numbers are listed in
[benchmarks.md §2](documentation/benchmarks.md#2-limits-of-these-numbers).

| Result | Value |
|---|---|
| OTP queue wait with 10,000 bulk emails in the same run | p95 42 ms |
| OTP queue wait behind about 3,000 waiting bulk emails, dedicated pools | p95 131 ms |
| The same on one shared pool | p95 1869 ms |
| Requests that failed without a fault | 0 of 151,751 |
| Accepted notifications lost or sent twice under faults (Redis stop, worker kill, 20% transient errors) | 0 of 27,268 |
| Retried sends that then succeeded, 20% of attempts failing | 1,806 of 1,807 |
| API latency at 10 requests/s | p50 89 ms, p95 220 ms |
| Highest API throughput reached | 48.7 requests/s |

Against the targets:

| Target | Goal | Measured | Verdict |
|---|---|---|---|
| NFR-P1 | API p95 < 100 ms at 200 requests/s | p95 220 ms at 10 requests/s; ceiling 48.7 requests/s | **Missed** ([why](documentation/benchmarks.md#61-nfr-p1-api-p95--100-ms-at-200-requestss)) |
| NFR-P2 | OTP queue wait p95 < 1 s during 10,000 bulk emails | p95 42 ms; 131 ms behind a backlog | **Met** |
| NFR-P3 | OTP end-to-end p95 < 3 s under the same load | p95 240 ms; 1038 ms with a backlog | **Met** |
| NFR-P4 | Bulk throughput ≥ 100 emails/s | 46.6 emails/s | **Missed** ([why](documentation/benchmarks.md#62-nfr-p4-bulk-throughput--100-emailss)) |
| NFR-P5 | Outbox relay lag p95 < 2 s | not measured directly | **Open** |

---

## Claims and evidence

Every claim here points to a check or a recorded run.

| Claim | Evidence |
|---|---|
| Async API that never waits for the provider | [Phase 2 acceptance 1](documentation/phases.md#phase-2--asynchronous-processing) |
| Dedicated worker pools isolate OTP from bulk | [benchmarks.md §5](documentation/benchmarks.md#5-queue-isolation-what-a-and-b-show), scenarios 0, A and B |
| Secure OTP: `secrets`, Redis TTL, rate limits, no plain code stored | [Phase 3 acceptance 1 to 6](documentation/phases.md#phase-3--secure-otp-service) |
| Outbox, idempotency, backoff, dead letters | [Phase 4 acceptance 1 to 7](documentation/phases.md#phase-4--reliability-and-fault-tolerance), [scenario D](documentation/benchmarks.md#47-scenario-d-fault-runs) |
| Tenant isolation and sandboxed templates | [Phase 1 acceptance 3 to 5](documentation/phases.md#phase-1--core-notification-service) |
| Structured logs without secrets, metrics, dashboard | [Phase 5 acceptance 4 and 5](documentation/phases.md#phase-5--monitoring-and-tracking) |
| Every number in this README | [benchmarks.md](documentation/benchmarks.md) |

---

## Not built yet

| Item | State |
|---|---|
| Amazon SES provider and delivery/bounce webhooks (`DELIVERED`, `BOUNCED`) | Deferred |
| Health endpoints, CI, cloud deployment | Phase 6, open |
| NFR-P1 and NFR-P4 targets | Missed, reasons in [benchmarks.md §6](documentation/benchmarks.md#6-missed-targets) |

---

## Documentation

| File | Content |
|---|---|
| [prd.md](documentation/prd.md) | Requirements and targets |
| [architecture.md](documentation/architecture.md) | Design, data model, queues, API |
| [phases.md](documentation/phases.md) | Plan, progress and acceptance evidence |
| [benchmarks.md](documentation/benchmarks.md) | Load test setup, commands and raw numbers |
| [rules.md](documentation/rules.md) | Engineering rules |
| [load_tests/README.md](load_tests/README.md) | How to run the load tests |
