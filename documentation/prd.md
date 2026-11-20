# NotifyX — Product Requirements Document (PRD)

| | |
|---|---|
| **Product** | NotifyX — Scalable Asynchronous Email Notification Platform |
| **Status** | Draft v1.0 |
| **Last updated** | 2026-11-19 |
| **Source** | [NotifyX_Project_Overview.md](NotifyX_Project_Overview.md) |
| **Related docs** | [architecture.md](architecture.md) · [rules.md](rules.md) · [phases.md](phases.md) · [testing-strategy.md](testing-strategy.md) |

---

## 1. Summary

NotifyX is a centralized, multi-tenant email notification service. Client applications (e-commerce, authentication, SaaS, marketing) call one REST API to send templated emails and one-time passwords (OTPs). NotifyX:

- accepts a request and returns a notification ID immediately, without waiting for the email provider;
- delivers asynchronously through Celery workers, with **time-sensitive OTPs isolated from bulk traffic** in a dedicated worker pool;
- survives broker and provider failures without losing accepted notifications (transactional outbox, retries, dead-letter queue);
- tracks every email from acceptance to delivery, bounce or failure.

NotifyX is also a portfolio project. The bar is not "it sends email" but "every engineering decision is deliberate, tested and measured".

## 2. Problem statement

Every application that sends email re-implements the same plumbing — provider integration, templates, retries, bounce handling, OTP security, rate limits — and fails in the same ways:

| Failure | Consequence |
|---|---|
| The API thread blocks on the email provider | API latency follows provider latency; provider outages become API outages |
| A newsletter blast fills the shared queue | Login OTPs arrive after they expire |
| The broker goes down between "saved to DB" and "queued" | Emails are silently lost |
| OTPs are logged or stored in plaintext | A log or cache leak becomes an account takeover |
| No feedback from the provider | Nobody knows whether an email was delivered or bounced |

## 3. Goals and non-goals

### Goals

| ID | Goal |
|---|---|
| G1 | **Single integration point** — one authenticated REST API for all client applications. |
| G2 | **Non-blocking API** — requests are accepted and acknowledged without waiting for the provider. |
| G3 | **OTP isolation** — OTP latency stays low regardless of bulk volume. |
| G4 | **No silent loss** — every accepted notification reaches a terminal or observable state. |
| G5 | **Secure OTPs** — generation, storage, delivery and verification follow §6.4. |
| G6 | **Traceable lifecycle** — status, every attempt and every provider event are recorded per notification. |
| G7 | **Measurable** — metrics and a reproducible load test back every performance claim. |

### Non-goals

- **Exactly-once delivery.** Network failures can cause duplicate sends even with an idempotent application. NotifyX provides at-least-once processing with duplicate protection.
- **Channels other than email** (SMS, push, in-app). The design must not preclude them, but they are not built.
- **Marketing campaign tooling** — audience lists, scheduling, A/B tests, unsubscribe management UI.
- **An end-user web UI.** Operators use Django admin, Grafana and the API.
- **Attachments.**
- **Multi-region or active-active deployment.**

## 4. Users and stakeholders

| Persona | Who | Needs |
|---|---|---|
| **Client application** (integrator) | A backend system calling NotifyX with an API key | Simple API, fast acknowledgement, status lookup, safe retries, clear errors |
| **Platform operator** | The developer running NotifyX | Provision API clients, inspect failures, replay dead letters, dashboards |
| **Email recipient** | End user of a client application | Receives the OTP before it expires; no stale codes, minimal duplicates |
| **Reviewer** | Interviewer or recruiter reading the repo | Clear docs, measured results, honest claims |

## 5. User stories

| ID | Story |
|---|---|
| US-01 | As an **auth service**, I send a login OTP to a user's email and later verify the code they typed, so I don't build OTP logic myself. |
| US-02 | As an **e-commerce app**, I send an order receipt rendered from a template with order data and get a notification ID back immediately. |
| US-03 | As a **client app**, I retry a timed-out HTTP call with the same `Idempotency-Key` and no duplicate email is created. |
| US-04 | As a **client app**, I look up a notification's status (`QUEUED`, `SENT`, `DELIVERED`, `BOUNCED`, …). |
| US-05 | As a **marketing app**, I send thousands of newsletters without slowing anyone's OTPs. |
| US-06 | As a **SaaS app**, I create and version my own email templates. |
| US-07 | As an **operator**, I see throughput, queue depth, latency and failures on a Grafana dashboard. |
| US-08 | As an **operator**, I list dead-lettered notifications and replay them after fixing the cause. |
| US-09 | As an **operator**, I create, deactivate and rotate API keys for client applications. |

## 6. Functional requirements

**Priority:** **M** = Must (required for the phase to be done) · **S** = Should · **C** = Could.
**Phase** refers to [phases.md](phases.md).

### 6.1 API clients and authentication

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-1.1 | Each client application is an `APIClient` with a name, an active flag and one API key. | M | 1 |
| FR-1.2 | Requests authenticate with `Authorization: Api-Key <key>`. Keys are random, shown once at creation, and stored only as a hash. | M | 1 |
| FR-1.3 | Missing, unknown or deactivated keys receive `401`. | M | 1 |
| FR-1.4 | **Tenant isolation:** a client can only read or act on its own notifications, templates and OTP challenges. Another client's resource returns `404`, never `403`, so existence is not revealed. | M | 1 |
| FR-1.5 | Operators create and deactivate clients via a management command and Django admin. Key rotation replaces the key. | M | 1 |
| FR-1.6 | Per-client rate limits on every endpoint; exceeding them returns `429` with `Retry-After`. | M | 3 |
| FR-1.7 | A client may have its own `from_email` (must be a verified sender identity); otherwise `DEFAULT_FROM_EMAIL` is used. | S | 1 |
| FR-1.8 | Zero-downtime key rotation (two active keys during a grace period). | C | — |

### 6.2 Notifications

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-2.1 | `POST /api/v1/notifications/` accepts `recipient`, `template`, `context` and `priority` (`high` \| `normal` \| `low`, default `normal`) and returns `202 Accepted` with the notification ID and status. *(Phase 1 sends synchronously; Phase 2 makes it asynchronous.)* | M | 1 → 2 |
| FR-2.2 | Validation: valid email address; template exists, is active and is visible to the client; `context` is a JSON object ≤ 32 KB; the template renders with the given context (missing variables → `400`). | M | 1 |
| FR-2.3 | Optional `Idempotency-Key` header: same key + same body returns the original notification (`200`); same key + different body returns `409`. | S | 4 |
| FR-2.4 | `GET /api/v1/notifications/{id}/` returns status, lifecycle timestamps, attempt count, last error code and provider message ID. | M | 1 |
| FR-2.5 | `GET /api/v1/notifications/` lists the client's notifications, newest first, cursor-paginated, filterable by `status`, `kind`, `recipient` and creation time range. | M | 1 |
| FR-2.6 | Notifications follow the status lifecycle in §7; invalid transitions are rejected. | M | 1 |
| FR-2.7 | `priority` maps to message priority **within the bulk queue** (best-effort ordering). Client input can never route a message to the OTP worker pool. | S | 2 |
| FR-2.8 | `POST /api/v1/notifications/{id}/cancel/` cancels a `PENDING` or `QUEUED` notification. | C | — |
| FR-2.9 | Batch endpoint accepting many recipients in one request. | C | — |

### 6.3 Email templates

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-3.1 | `POST /api/v1/templates/` creates a template with `name` (slug, unique per client), `subject`, `html_body` and/or `text_body` (at least one body required). | M | 1 |
| FR-3.2 | Templates use Jinja2 syntax and render in a **sandbox** with HTML autoescaping; undefined variables are errors. | M | 1 |
| FR-3.3 | Template syntax is validated at creation; syntax errors return `400` with the line number. | M | 1 |
| FR-3.4 | Templates are **versioned and immutable**: an update creates version *n+1*; each notification records the exact version it was rendered from. | S | 1 |
| FR-3.5 | `GET /api/v1/templates/` and `GET /api/v1/templates/{name}/` list and retrieve templates; `PUT` creates a new version. | S | 1 |
| FR-3.6 | System templates (e.g. the default OTP email) are seeded by migration and visible to all clients; a client template with the same name overrides it. | S | 3 |

### 6.4 OTP service

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-4.1 | `POST /api/v1/otp/send/` with `recipient` and `purpose` generates a six-digit code using Python's `secrets` module and returns `202` with `challenge_id`, `notification_id` and `expires_at`. The code is never returned. | M | 3 |
| FR-4.2 | The code is stored for verification only as `HMAC-SHA256(server secret, challenge_id + code)` in Redis with a TTL equal to the expiry. **No plaintext code is ever stored in Redis, PostgreSQL, broker messages, logs or API responses.** | M | 3 |
| FR-4.3 | The worker obtains the code from a separate, **encrypted** Redis entry with the same TTL; the broker message carries only IDs. | M | 3 |
| FR-4.4 | Expiry is configurable (default 300 s, allowed range 60–900 s). | M | 3 |
| FR-4.5 | `POST /api/v1/otp/verify/` with `challenge_id` and `code` verifies with a constant-time comparison. A successful verification consumes the challenge (single use). | M | 3 |
| FR-4.6 | Maximum 5 verification attempts per challenge (configurable); exceeding it invalidates the challenge. Concurrent attempts cannot exceed the limit. | M | 3 |
| FR-4.7 | Sending a new OTP for the same (client, recipient, purpose) invalidates the previous challenge; an older OTP email not yet sent is cancelled. | M | 3 |
| FR-4.8 | Resend cooldown (default 60 s) and per-recipient cap (default 5 per hour) return `429` with `Retry-After`. | M | 3 |
| FR-4.9 | A code is never delivered after its expiry; such notifications end `CANCELLED`. | M | 3 |
| FR-4.10 | Verification errors do not distinguish "expired" from "never existed". | S | 3 |
| FR-4.11 | `purpose` is one of a configured set (default: `login`, `password_reset`, `email_verification`). | S | 3 |

### 6.5 Asynchronous processing

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-5.1 | Email delivery runs in Celery workers, never in the API request. | M | 2 |
| FR-5.2 | Separate queues with **dedicated worker pools**: `otp` (OTP emails only) and `bulk` (all other emails). | M | 2 |
| FR-5.3 | Routing is decided by NotifyX from the notification kind, never from client input. | M | 2 |
| FR-5.4 | Each worker pool's concurrency is configured and scaled independently. | M | 2 |

### 6.6 Reliability and fault tolerance

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-6.1 | Transient failures are retried with exponential backoff and jitter up to a maximum (bulk: 5 retries; OTP: 3 retries and never past expiry). | M | 4 |
| FR-6.2 | Permanent failures (rejected message, invalid recipient) are not retried and end `FAILED`. | M | 4 |
| FR-6.3 | Notifications that exhaust retries or hit an unexpected error are recorded in a **dead-letter store**, visible in admin and replayable by command. | M | 4 |
| FR-6.4 | **Transactional outbox:** the notification row and its publish event are written in one database transaction; a relay publishes pending events. A broker outage delays notifications but never loses them. | M | 4 |
| FR-6.5 | **Idempotent processing:** a redelivered task for a notification that is already `SENT` (or later) does nothing. Every send attempt is recorded with its outcome. | M | 4 |
| FR-6.6 | Delivery goes through a provider abstraction: Amazon SES in production, SMTP (Mailpit) in development, a fake provider for tests and load tests. | M | 1 (SMTP, fake) · 4 (SES) |
| FR-6.7 | Notifications stuck in `PROCESSING` past a lease are recovered automatically. | S | 4 |
| FR-6.8 | Circuit breaker that pauses sending while the provider is failing. | C | — |

### 6.7 Delivery tracking

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-7.1 | `POST /api/v1/webhooks/email/` receives SES events via Amazon SNS, verifies the SNS signature and topic, and handles subscription confirmation. | M | 5 |
| FR-7.2 | Event mapping: Delivery → `DELIVERED`; permanent Bounce → `BOUNCED`; transient bounce and Complaint are recorded and counted without changing status. | M | 5 |
| FR-7.3 | Duplicate webhook deliveries are ignored (unique provider event ID). | M | 5 |
| FR-7.4 | Out-of-order events never move a notification backwards in its lifecycle. | M | 5 |
| FR-7.5 | Every provider event is stored with its raw payload for a limited retention period. | M | 5 |

### 6.8 Analytics and observability

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-8.1 | `GET /api/v1/analytics/` returns, for the calling client and a date range ≤ 31 days: counts by status; delivery, bounce and complaint rates; average and p95 queue wait and end-to-end latency by kind; retry counts. | M | 5 |
| FR-8.2 | Structured JSON logs carrying request, client, notification and task IDs; secrets and OTPs are never logged. | M | 5 |
| FR-8.3 | Prometheus metrics for the API, queues, workers, outbox and provider, with a provisioned Grafana dashboard. | M | 5 |
| FR-8.4 | Liveness (`/health/live/`) and readiness (`/health/ready/`, checks PostgreSQL and Redis) endpoints. | S | 6 |

### 6.9 Developer experience and documentation

| ID | Requirement | Pri | Phase |
|---|---|---|---|
| FR-9.1 | OpenAPI 3 schema at `/api/schema/` and interactive docs at `/api/docs/`. | M | 1 (generated) · 6 (polished) |
| FR-9.2 | `docker compose up` runs the complete stack. | M | 6 |
| FR-9.3 | README covering setup, architecture summary and measured benchmark results. | M | 6 |
| FR-9.4 | An automated test suite organized by layer (unit, API, integration, security, reliability, end-to-end) plus Locust load tests, documented in [testing-strategy.md](testing-strategy.md). | M | 1 → 6 |
| FR-9.5 | A CI pipeline (GitHub Actions) that runs the tests, coverage gates, lint, migration check and Docker build on every push and pull request. | M | 6 |

## 7. Notification lifecycle

```
PENDING → QUEUED → PROCESSING → SENT → DELIVERED
Failure / terminal: FAILED, BOUNCED, CANCELLED
```

| Status | Meaning | Terminal? |
|---|---|---|
| `PENDING` | Accepted and stored; publish event written to the outbox. | No |
| `QUEUED` | Published to the broker (also used while waiting for a retry). | No |
| `PROCESSING` | A worker has claimed it and is sending. | No |
| `SENT` | **The provider accepted the request.** Not proof of delivery. | Terminal for providers without delivery events (SMTP, fake) |
| `DELIVERED` | **The provider reported a delivery event.** | Yes |
| `BOUNCED` | The provider reported a permanent bounce. | Yes |
| `FAILED` | Permanent error, or retries exhausted. May be replayed from the dead-letter store. | Yes (unless replayed) |
| `CANCELLED` | OTP expired or superseded before sending, or cancelled by the client. | Yes |

The full transition table lives in [architecture.md §6](architecture.md#6-notification-state-machine).

## 8. Non-functional requirements

> **All numeric performance and reliability values below are targets to validate in Phase 6, not results.** No number goes into the README or a resume until a recorded test run supports it.

### 8.1 Performance targets

| ID | Measure | Target |
|---|---|---|
| NFR-P1 | `POST /api/v1/notifications/` latency at 200 req/s | p95 < 100 ms, independent of provider latency |
| NFR-P2 | OTP queue wait (queued → worker start) while 10,000 bulk emails are processing | p95 < 1 s |
| NFR-P3 | OTP end-to-end (API accepted → provider accepted) under the same load | p95 < 3 s |
| NFR-P4 | Bulk throughput against the fake provider (100 ms simulated latency) on one host | ≥ 100 emails/s |
| NFR-P5 | Outbox relay lag when the fast path fails | p95 < 2 s |

### 8.2 Reliability targets

| ID | Scenario | Target |
|---|---|---|
| NFR-R1 | Redis stopped for 60 s during a 1,000-email run | 0 accepted notifications lost; all reach a terminal state after recovery |
| NFR-R2 | A worker process killed mid-task | 0 lost; the task is redelivered |
| NFR-R3 | 20% injected transient provider failures | ≥ 99% end `SENT`; the remainder are in the dead-letter store; none stuck |
| NFR-R4 | Duplicate sends | 0 in normal operation; under injected crashes, measured and reported (non-zero is expected with at-least-once) |

### 8.3 Security

| ID | Requirement |
|---|---|
| NFR-S1 | OTP handling meets FR-4.1 – FR-4.10. |
| NFR-S2 | API keys are stored hashed; all secrets come from environment variables; no secret is committed. |
| NFR-S3 | Production runs with `DEBUG=False`, HTTPS, HSTS and secure cookies (already enforced in settings). |
| NFR-S4 | Recipient addresses are masked in logs; raw provider payloads are kept ≤ 30 days. |
| NFR-S5 | Client-supplied templates cannot execute arbitrary code (Jinja2 sandbox). |
| NFR-S6 | Webhooks are authenticated by SNS signature verification and a topic allowlist. |

### 8.4 Scalability, observability and maintainability

- **Scalability:** the API, workers and outbox relay are stateless and scale horizontally; PostgreSQL is the source of truth; multiple relay instances can run concurrently.
- **Observability:** any notification can be traced by its ID across logs, attempts, provider events and metrics.
- **Maintainability:** test coverage per §8.5; lint-clean (`ruff`); typed public service functions; docs updated at the end of each phase.
- **Portability:** the whole stack runs in Docker on Linux. Local development of the Django API on Windows is supported; Celery workers run in Docker because Celery's prefork pool does not support Windows.

### 8.5 Quality and testing

| ID | Requirement |
|---|---|
| NFR-Q1 | Automated tests exist at every layer: unit, API, integration, security, reliability, end-to-end and performance ([testing-strategy.md §3](testing-strategy.md#3-test-layers)). pytest + pytest-django is the test runner. |
| NFR-Q2 | Tests run against real PostgreSQL and Redis and a real Celery worker. SQLite and Celery eager mode are never used to claim correctness. |
| NFR-Q3 | Coverage ≥ 80% overall on `apps/` and 90–100% on OTP logic, gated in CI from Phase 6. Coverage is a floor, not proof of quality. |
| NFR-Q4 | Every failure scenario ([testing-strategy.md §11](testing-strategy.md#11-reliability-and-failure-testing)) and security requirement ([§12](testing-strategy.md#12-security-testing)) has an automated test. |
| NFR-Q5 | The full regression suite runs in GitHub Actions on every push and pull request; a red pipeline blocks merging. |

## 9. Success metrics

From the overview's engineering metrics. Each is measured by the Phase 6 load tests ([testing-strategy.md §13](testing-strategy.md#13-performance-and-load-testing)) and recorded in `documentation/benchmarks.md`.

| Metric | What it demonstrates | How it is measured |
|---|---|---|
| API response latency | The API doesn't wait for email delivery | Locust response times for `POST /notifications/` |
| Queue processing latency | OTPs are processed quickly | `processing_started_at − queued_at` per notification, by kind |
| Throughput | Emails processed per second | `SENT` count over the run window |
| Retry success rate | Recovery from temporary provider failures | Fake provider with injected transient failures |
| Duplicate rate | Idempotency effectiveness | Fake provider records sends per notification ID |
| Queue isolation | Bulk traffic doesn't consume OTP capacity | OTP latency with 10,000 bulk + 100 OTP, **compared against a baseline without bulk traffic and a control run with a single shared pool** |
| Resource usage | Cost of the throughput achieved | CPU and memory per container (`docker stats`) during each run |

## 10. Constraints and assumptions

- **Stack** (fixed by the overview): Python 3.14, Django 6.0 + DRF, Celery, Redis, PostgreSQL, Jinja2, Amazon SES, Docker, Prometheus + Grafana, pytest. No second web framework.
- **Amazon SES sandbox:** sending is restricted to verified recipients and 200 messages per 24 hours. Development uses Mailpit; load tests use the fake provider; production access is requested before deployment.
- **Redis as broker:** no native dead-letter queue; priorities within one queue are emulated and approximate; unacknowledged messages are redelivered after the visibility timeout.
- **Email providers can duplicate:** delivery is at-least-once.
- **Single region**, single PostgreSQL primary.

## 11. Risks and mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Redis outage | Notifications can't be queued; OTPs can't be stored | Outbox keeps notifications safe; OTP send fails fast with `503` so the client can retry |
| SES throttling or outage | Delayed delivery | Exponential backoff, dead-letter store, replay; alerting on failure rate |
| Duplicate sends | Recipient annoyance | Worker idempotency, provider message ID tracking, notification ID tagged on every SES message |
| OTP brute force | Account takeover in client apps | 6 digits, ≤ 5 attempts, short expiry, send/verify rate limits, HMAC with server secret |
| Bulk traffic starves OTPs | Codes expire before arrival | Dedicated OTP worker pool; measured in Phase 6 |
| Server-side template injection | Remote code execution | Jinja2 `SandboxedEnvironment` |
| Webhook spoofing | False delivery statuses | SNS signature verification + topic allowlist |
| Redis evicts broker messages or OTP keys under memory pressure | Lost tasks or codes | `maxmemory-policy noeviction`, AOF persistence |
| Retry countdown longer than the broker visibility timeout | Duplicate execution | Retry cap (600 s) far below visibility timeout (3600 s), checked at startup |
| Scope creep | Project never finishes | Strict phase order in [phases.md](phases.md); AI boundaries in [rules.md](rules.md) |
| Overclaiming results | Credibility loss in interviews | Claims only from recorded benchmark runs |
| Tests pass but miss real distributed behavior (eager Celery, SQLite, over-mocking) | Bugs in routing, serialization, transactions or concurrency reach production | Real PostgreSQL, Redis and Celery worker in integration tests; `transaction=True` tests for the outbox; mocks only at boundaries |

## 12. Future scope (not planned)

SMS / push channels · scheduled sends · batch endpoint · application-level suppression list (SES's account-level suppression list applies meanwhile) · `List-Unsubscribe` headers for newsletters · per-client quotas and billing · multi-provider failover (SES → SMTP) · circuit breaker · operator web UI · attachments.

## 13. Open questions

| # | Question | Proposed default |
|---|---|---|
| 1 | Do receipts and password resets need a third "transactional" queue between `otp` and `bulk`? | Decide from Phase 6 measurements |
| 2 | Retention for notifications and raw provider payloads? | 90 days / 30 days |
| 3 | Cloud target: one EC2 host with Docker Compose, or ECS Fargate + RDS + ElastiCache? | EC2 + Compose (cost); document the managed alternative |
| 4 | Application-level suppression list, or rely on SES account-level suppression? | Rely on SES; record bounces and complaints |
| 5 | Must newsletters carry `List-Unsubscribe` before marketing clients are allowed? | Yes, if marketing sends go to real users |
| 6 | Restructure the existing scaffold to the target layout ([architecture.md §12](architecture.md#12-folder-and-file-structure))? | Yes, as the first task of Phase 1 |

## 14. Release plan

Six phases, roughly one week each — details, tasks and acceptance criteria in [phases.md](phases.md).

| Phase | Theme | Week |
|---|---|---|
| 1 | Core notification service (synchronous send) | 1 |
| 2 | Asynchronous processing and queue isolation | 2 |
| 3 | Secure OTP service | 3 |
| 4 | Reliability and fault tolerance | 4 |
| 5 | Monitoring and delivery tracking | 5 |
| 6 | Production readiness, load testing, deployment | 6 |
