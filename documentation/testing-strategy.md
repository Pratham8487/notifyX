# NotifyX — Testing Strategy

| | |
|---|---|
| **Last updated** | 2026-11-19 |
| **Related docs** | [prd.md](prd.md) · [architecture.md](architecture.md) · [rules.md](rules.md) · [phases.md](phases.md) |

How NotifyX is verified: tools, test layers, folder layout, configuration, what each layer must cover, commands, CI and quality targets. The binding rules are summarized in [rules.md §10](rules.md#10-testing-rules); this document holds the detail.

Code samples are illustrative. Adapt names to the final code, but keep the approach.

---

## 1. Principles

1. **pytest is the test runner.** Tests are plain pytest functions using pytest-django. Django's testing utilities (database access, `override_settings`, `on_commit` capture, transactional tests) are used *through* pytest, not through `manage.py test` or `unittest.TestCase` classes.
2. **Test against PostgreSQL, never SQLite.** NotifyX relies on transactions, `SELECT … FOR UPDATE SKIP LOCKED`, JSONB and partial indexes.
3. **Exercise the real broker and worker.** `CELERY_TASK_ALWAYS_EAGER` runs tasks in-process and skips the broker, serialization and routing; Celery's docs warn it is not a substitute for testing with a real worker. NotifyX never enables it.
4. **Failure paths are first-class.** Every retry, timeout, duplicate and outage scenario in §11 has a test.
5. **Coverage is a floor, not proof.** A test can execute a line without verifying its behavior. Every test asserts outcomes.
6. **Test first.** New behavior follows the TDD loop in §19.
7. **No real external delivery.** Tests never call AWS or real inboxes.

## 2. Toolkit

| Requirement | Tool | Introduced | Importance |
|---|---|---|---|
| Main test framework | pytest | Phase 1 | Essential |
| Django integration | pytest-django | Phase 1 | Essential |
| API testing | DRF `APIClient` (`rest_framework.test`) | Phase 1 | Essential |
| Mocking external services | pytest-mock (`mocker` fixture) | Phase 1 | Essential |
| Test data | factory-boy | Phase 1 | Essential |
| Code coverage | pytest-cov | Phase 1 | Essential |
| Code quality | Ruff (lint + format) | Phase 1 | Essential |
| Celery worker testing | `celery[pytest]` + `celery.contrib.testing.worker.start_worker` | Phase 2 | Essential |
| SES request validation | botocore `Stubber` (ships with boto3; no extra package) | Phase 4 | Essential for SES |
| Load testing | Locust | Phase 6 | Later phase |
| CI automation | GitHub Actions | Phase 6 (a lint + unit job may start earlier) | Later phase |

Test tooling lives only in `requirements/development.txt`, never in `base.txt` or `production.txt`:

```bash
pip install pytest pytest-django pytest-cov pytest-mock factory-boy
pip install "celery[pytest]"      # same Celery version as base.txt
pip install locust
pip install ruff
```

Then pin the exact installed versions (`==`) in `requirements/development.txt`, after checking that each one supports Python 3.14.

## 3. Test layers

| Layer | Purpose | Runs against | Location | Marker |
|---|---|---|---|---|
| **Unit** | Individual functions, services, models and business rules | Python; PostgreSQL only when a model is under test | `tests/unit/` | `unit` |
| **API** | Endpoints exactly as a client application uses them | PostgreSQL + Redis (cache) | `tests/api/` | `api` |
| **Integration** | Components working together | PostgreSQL + Redis + embedded Celery worker | `tests/integration/` | `integration` |
| **Security** | OTP secrecy, auth, tenant isolation, webhooks, templates | As needed | `tests/security/` | `security` |
| **Reliability** | Retries, failures, duplicates, outages | PostgreSQL + Redis + worker + fault injection | `tests/reliability/` | `reliability` |
| **End-to-end** | Complete workflow over HTTP against the running stack | `docker compose` stack | `tests/e2e/` | `e2e` |
| **Performance** | Latency, throughput, concurrency, queue isolation | `docker compose` stack | `load_tests/` | Locust, not pytest |
| **Regression** | Old features keep working | The whole pytest suite | all | Runs in CI on every push and PR |

Most tests are unit and API tests, fewer are integration tests, and only a handful are end-to-end.

## 4. Folder structure

```text
notifyX/                                  # repository root
├── pytest.ini                            # pytest configuration (§5.1)
├── pyproject.toml                        # ruff + coverage configuration
├── config/settings/test.py               # test settings (§5.2)
├── tests/
│   ├── conftest.py                       # shared fixtures, layer markers, Celery plugin
│   ├── factories.py                      # factory-boy factories
│   ├── helpers.py                        # wait_for_status(), scan helpers for secrecy tests
│   ├── unit/
│   │   ├── test_otp.py
│   │   ├── test_email_renderer.py
│   │   ├── test_retry_policy.py
│   │   ├── test_state_machine.py
│   │   ├── test_validators.py
│   │   ├── test_error_classification.py
│   │   ├── test_tasks.py
│   │   └── test_ses_events.py
│   ├── api/
│   │   ├── test_authentication.py
│   │   ├── test_notification_api.py
│   │   ├── test_template_api.py
│   │   ├── test_otp_api.py
│   │   ├── test_webhook_api.py
│   │   └── test_analytics_api.py
│   ├── integration/
│   │   ├── conftest.py                   # embedded worker fixture (§10)
│   │   ├── test_notification_flow.py
│   │   ├── test_celery_worker.py
│   │   ├── test_otp_store.py
│   │   ├── test_outbox.py
│   │   └── test_provider_webhook.py
│   ├── security/
│   │   ├── test_otp_security.py
│   │   ├── test_api_permissions.py
│   │   ├── test_template_sandbox.py
│   │   ├── test_webhook_security.py
│   │   └── test_secrets_exposure.py
│   ├── reliability/
│   │   ├── test_retries.py
│   │   ├── test_provider_failures.py
│   │   ├── test_duplicate_processing.py
│   │   └── test_broker_outage.py
│   └── e2e/
│       ├── test_notification_e2e.py
│       └── test_otp_e2e.py
└── load_tests/
    ├── locustfile.py
    └── README.md                         # how to run each scenario (§13)
```

The email-templates app is `apps/email_templates/` (architecture decision D11), so its renderer tests live in `test_email_renderer.py`.

## 5. Configuration

### 5.1 `pytest.ini`

```ini
[pytest]
DJANGO_SETTINGS_MODULE = config.settings.test
python_files = test_*.py
testpaths = tests
addopts =
    -ra
    --strict-markers
    --strict-config
markers =
    unit: Unit tests
    api: API tests
    integration: Integration tests (PostgreSQL + Redis + Celery worker)
    security: Security tests
    reliability: Failure-injection and reliability tests
    e2e: End-to-end tests against the running compose stack
    slow: Slow-running tests
```

Keep all pytest configuration in `pytest.ini`. Don't also add `[tool.pytest.ini_options]` to `pyproject.toml`, because pytest uses only one config file.

Layer markers are applied automatically from the folder name, so nobody has to remember them:

```python
# tests/conftest.py
import os

import pytest

pytest_plugins = ("celery.contrib.pytest",)  # Celery test fixtures

LAYERS = {"unit", "api", "integration", "security", "reliability", "e2e"}


def pytest_collection_modifyitems(config, items):
    for item in items:
        layer = item.path.parent.name
        if layer in LAYERS:
            item.add_marker(getattr(pytest.mark, layer))
        if layer == "e2e" and not os.environ.get("E2E_BASE_URL"):
            item.add_marker(
                pytest.mark.skip(reason="E2E_BASE_URL not set; compose stack not running")
            )
```

### 5.2 Test settings — `config/settings/test.py`

| Concern | Test setting |
|---|---|
| Database | Real PostgreSQL. pytest-django creates a dedicated `test_<POSTGRES_DB>` database and drops it afterwards (`--reuse-db` keeps it between local runs). |
| Redis | Isolated logical databases **10 / 11 / 12** (broker / cache / OTP), never the development databases 0–2. `TEST_REDIS_URL` can point to a dedicated test instance instead. |
| Celery | `CELERY_TASK_ALWAYS_EAGER = False`, set explicitly; broker on Redis db 10. |
| Email | `EMAIL_PROVIDER = "fake"`, so no real delivery. AWS variables get dummy values (`AWS_ACCESS_KEY_ID=testing`). |
| OTP | Short expiry (`OTP_TTL_SECONDS = 5`, `OTP_TTL_MIN_SECONDS = 1`); fixed test `OTP_HASH_SECRET`; a generated Fernet key. |
| Logging | structlog routed through the standard library so pytest's `caplog` captures every line, which the secrecy tests need. |

```python
# config/settings/test.py
from cryptography.fernet import Fernet
from decouple import config

from .base import *  # noqa: F403

DEBUG = False

TEST_REDIS_URL = config("TEST_REDIS_URL", default="redis://localhost:6379")
CELERY_BROKER_URL = f"{TEST_REDIS_URL}/10"
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": f"{TEST_REDIS_URL}/11",
    }
}
REDIS_OTP_URL = f"{TEST_REDIS_URL}/12"

CELERY_TASK_ALWAYS_EAGER = False  # never eager — see testing-strategy §1

EMAIL_PROVIDER = "fake"
FAKE_PROVIDER_LATENCY_MS = 0

OTP_HASH_SECRET = "test-only-otp-hash-secret"
OTP_ENCRYPTION_KEY = Fernet.generate_key().decode()
OTP_TTL_MIN_SECONDS = 1
OTP_TTL_SECONDS = 5
```

`CACHES` and the broker URL must be **redefined** here, not just their source variables, because `base.py` builds them at import time.

**Redis isolation guard.** The `api`, `integration`, `security` and `reliability` folders each have an autouse fixture that flushes test databases 10–12 before every test. It refuses to run against any database below 10:

```python
@pytest.fixture(autouse=True)
def clean_test_redis():
    for url in (
        settings.CELERY_BROKER_URL,
        settings.CACHES["default"]["LOCATION"],
        settings.REDIS_OTP_URL,
    ):
        client = redis.Redis.from_url(url)
        db = client.connection_pool.connection_kwargs["db"]
        assert db >= 10, f"Refusing to flush non-test Redis db {db}"
        client.flushdb()
    yield
```

### 5.3 Coverage — `pyproject.toml`

```toml
[tool.coverage.run]
source = ["apps"]
branch = true
omit = ["*/migrations/*"]

[tool.coverage.report]
show_missing = true
skip_covered = true
```

## 6. Fixtures and factories

**Name clash to watch:** DRF's test client is `rest_framework.test.APIClient`; NotifyX's model is `apps.clients.models.APIClient`. In tests, `api_client` always means the DRF test client. The NotifyX model is reached through the `client_app` fixture or `ClientAppFactory`, imported as `from apps.clients.models import APIClient as ClientApp`.

```python
# tests/conftest.py (continued)
import pytest
from rest_framework.test import APIClient

from apps.clients.services import create_client
from tests.factories import EmailTemplateFactory


@pytest.fixture
def api_client():
    """Unauthenticated DRF test client."""
    return APIClient()


@pytest.fixture
def client_app(db):
    """A registered client application; raw_key is available only in tests."""
    client, raw_key = create_client(name="test-shop")
    client.raw_key = raw_key
    return client


@pytest.fixture
def other_client_app(db):
    """A second tenant, for isolation tests."""
    client, raw_key = create_client(name="other-shop")
    client.raw_key = raw_key
    return client


@pytest.fixture
def auth_client(api_client, client_app):
    """DRF test client authenticated as client_app."""
    api_client.credentials(HTTP_AUTHORIZATION=f"Api-Key {client_app.raw_key}")
    return api_client


@pytest.fixture
def order_receipt_template(client_app):
    return EmailTemplateFactory(
        api_client=client_app,
        name="order_receipt",
        subject="Your order {{ order_id }}",
        html_body="<p>Hi {{ customer_name }}, you paid {{ amount }}.</p>",
    )


@pytest.fixture
def notification_payload():
    return {
        "recipient": "user@example.com",
        "template": "order_receipt",
        "priority": "normal",
        "context": {"customer_name": "John", "order_id": "ORD-1001", "amount": 2500},
    }


@pytest.fixture
def fake_provider():
    """The FakeProvider instance used by services; cleared before each test."""
    from apps.providers.registry import get_provider

    provider = get_provider()
    provider.reset()
    return provider
```

Factories (`tests/factories.py`) cover `ClientApp`, `EmailTemplate`, `Notification`, `NotificationAttempt`, `OutboxEvent` and `ProviderEvent`. Prefer factories over JSON fixtures, and fixtures over repeated setup code.

## 7. Unit testing

**Purpose:** test individual functions independently, quickly and without infrastructure.

| Function | Module | What to test |
|---|---|---|
| `generate_otp()` | `apps/otp/services.py` | Six characters, all digits; leading zeros kept; uses `secrets` |
| `hash_otp(code, challenge_id)` | `apps/otp/services.py` | Returns an HMAC hex digest, never the code; differs per `challenge_id` and per secret |
| `verify_otp_hash(code, stored_hash, challenge_id)` | `apps/otp/services.py` | `True` for the right code; `False` for a wrong code or a different challenge |
| `is_expired(expires_at, now)` | `apps/otp/services.py` | Before, exactly at, and after expiry |
| `calculate_retry_delay(kind, retry_number)` | `apps/notifications/retry.py` | Grows exponentially; jittered value within `[0, cap]`; OTP vs standard caps |
| `render_email(template, context)` | `apps/email_templates/rendering.py` | Subject, HTML and text rendered; HTML autoescaped; undefined variable → `TemplateError` |
| `validate_recipient(email)` | `apps/core/validators.py` | Rejects malformed addresses, CR/LF header injection, over-length input |
| `transition(...)` | `apps/notifications/services.py` | Every allowed and disallowed transition (needs DB) |
| `classify_error(exc)` | `apps/notifications/tasks.py` | Each exception maps to the action in [rules.md §7.3](rules.md#73-worker-errors) |
| `parse_ses_event(payload)` | `apps/providers/ses_events.py` | Each SES event type maps to the expected status/event |

```python
# tests/unit/test_otp.py
from datetime import UTC, datetime, timedelta

from apps.otp.services import generate_otp, hash_otp, is_expired, verify_otp_hash


def test_generate_otp_is_six_digits():
    otp = generate_otp()
    assert len(otp) == 6
    assert otp.isdigit()


def test_generate_otp_keeps_leading_zeros(mocker):
    mocker.patch("apps.otp.services.secrets.randbelow", return_value=42)
    assert generate_otp() == "000042"


def test_hash_is_not_plaintext():
    stored_hash = hash_otp("123456", challenge_id="c-1")
    assert "123456" not in stored_hash


def test_invalid_otp_is_rejected():
    stored_hash = hash_otp("123456", challenge_id="c-1")
    assert verify_otp_hash("999999", stored_hash, challenge_id="c-1") is False


def test_correct_code_for_another_challenge_is_rejected():
    stored_hash = hash_otp("123456", challenge_id="c-1")
    assert verify_otp_hash("123456", stored_hash, challenge_id="c-2") is False


def test_otp_is_expired_at_exact_expiry():
    expires_at = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
    assert is_expired(expires_at, now=expires_at - timedelta(seconds=1)) is False
    assert is_expired(expires_at, now=expires_at) is True
```

**Time:** time-dependent functions take a `now` argument, so tests pass explicit instants instead of freezing the clock or sleeping.

**Mocking rules (pytest-mock):**

- Mock at the **boundaries**: the email provider, the broker publish call, the Redis client, AWS clients. Never mock the function under test or its internal helpers.
- Patch where the name is **looked up** (`apps.notifications.tasks.services.deliver`), not where it's defined.
- Use `autospec=True` so mocks fail when signatures drift.
- Assert on calls *and* on resulting state.

## 8. API testing

**Purpose:** test the API the way another application uses NotifyX, through DRF's `APIClient` with JSON payloads and API-key authentication.

```python
# tests/api/test_notification_api.py
import pytest

pytestmark = pytest.mark.django_db


def test_create_notification_returns_202(auth_client, order_receipt_template, notification_payload):
    response = auth_client.post("/api/v1/notifications/", notification_payload, format="json")

    assert response.status_code == 202
    assert "id" in response.data


def test_missing_api_key_is_rejected(api_client, notification_payload):
    response = api_client.post("/api/v1/notifications/", notification_payload, format="json")

    assert response.status_code == 401
    assert response.data["error"]["code"] == "authentication_failed"
```

**Required cases** (exact responses follow the API contract in [architecture.md §10](architecture.md#10-api-design)):

| Case | Expected | File | Phase |
|---|---|---|---|
| Valid request | `202`, `id` returned | `test_notification_api.py` | 1 |
| Invalid payload (`context` not an object, > 32 KB) | `400 validation_error` | `test_notification_api.py` | 1 |
| Missing required fields | `400`, field named in `details` | `test_notification_api.py` | 1 |
| Invalid email address | `400 validation_error` | `test_notification_api.py` | 1 |
| Incorrect priority value | `400 validation_error` | `test_notification_api.py` | 1 |
| Unknown template / undefined variable | `400 template_error` | `test_notification_api.py` | 1 |
| Missing, invalid or inactive API key | `401 authentication_failed` | `test_authentication.py` | 1 |
| Another client's resource | `404 not_found` | `security/test_api_permissions.py` | 1 |
| Notification status retrieval | `200`, contract fields and timestamps | `test_notification_api.py` | 1 |
| Pagination and filtering | Cursor pages; filters by status, kind, recipient, date | `test_notification_api.py` | 1 |
| Error envelope | Every error has `code`, `message`, `request_id` | all API files | 1 |
| Template create / version / syntax error | `201` / new version / `400` with line number | `test_template_api.py` | 1 |
| Throttling | `429 rate_limited` + `Retry-After` | `test_otp_api.py`, `test_notification_api.py` | 3 |
| OTP send / verify responses | `202`; `200` / `400 otp_*` codes | `test_otp_api.py` | 3 |
| Duplicate `Idempotency-Key`, same body | `200` with the original notification | `test_notification_api.py` | 4 |
| Same key, different body | `409 idempotency_conflict` | `test_notification_api.py` | 4 |
| Webhook responses | `200` stored/duplicate, `403`, `400` | `test_webhook_api.py` | 5 |
| Analytics | Correct aggregates for known data; range > 31 days → `400` | `test_analytics_api.py` | 5 |
| OpenAPI schema | `python manage.py spectacular --fail-on-warn` succeeds | CI step | 1 |

## 9. Integration testing

**Purpose:** verify that multiple components work together. This matters most for NotifyX, because it is a distributed background-processing system.

The core workflow every integration suite protects:

1. A client calls the notification API.
2. Django creates the notification record.
3. An outbox event is saved in the same transaction.
4. The publisher sends a task to Redis.
5. A Celery worker receives the task.
6. The worker calls the email provider.
7. The notification status is updated.

| Integration | Test | File | Phase |
|---|---|---|---|
| Django + PostgreSQL | Notification and outbox event saved atomically; rollback saves neither | `test_outbox.py` | 1 / 4 |
| Django + Redis | OTP challenge stored hashed, with expiry; Lua scripts behave atomically | `test_otp_store.py` | 3 |
| Django + Celery | Task published after commit, to the correct queue, with IDs only | `test_celery_worker.py` | 2 |
| Celery + Redis | Worker receives and processes the right task from the right queue | `test_celery_worker.py` | 2 |
| Celery + email provider | Provider called once with the rendered message; status `SENT` | `test_notification_flow.py` | 2 |
| Webhook + PostgreSQL | Provider event stored once; delivery status updated | `test_provider_webhook.py` | 5 |

**Running:** start real services first, preferably through Docker Compose:

```bash
docker compose up -d postgres redis
pytest tests/integration/
```

**Transactions:**

- Use `@pytest.mark.django_db(transaction=True)` (or the `transactional_db` fixture) whenever the test depends on real COMMIT or ROLLBACK: the outbox, `on_commit` publishing, `select_for_update`, concurrency, and anything a Celery worker must read. The worker uses its own database connection and only sees committed data.
- When a test only needs to check that an `on_commit` callback was registered and what it does, use pytest-django's `django_capture_on_commit_callbacks` fixture instead. It's much faster.
- Concurrency tests (parallel OTP verification, two outbox relays) use `concurrent.futures.ThreadPoolExecutor`. Each thread closes its DB connection when done.

## 10. Celery testing

### Approach 1 — unit tests with mocks

Check that a task calls the right service and handles errors correctly, without a broker:

```python
# tests/unit/test_tasks.py
from apps.notifications.tasks import send_email


def test_send_email_task_calls_deliver(mocker):
    deliver = mocker.patch("apps.notifications.tasks.services.deliver", autospec=True)

    send_email.run("6f1c7a52-3b0e-4f6e-9d8a-1d2c3b4a5e6f")

    deliver.assert_called_once_with("6f1c7a52-3b0e-4f6e-9d8a-1d2c3b4a5e6f")
```

Also unit-test that a `TransientProviderError` leads to `self.retry` with the countdown from `calculate_retry_delay`, that a `PermanentProviderError` does not retry, and that an unexpected exception creates a dead letter.

### Approach 2 — real worker integration tests

Run a real (embedded) worker against the **real NotifyX Celery app**, the test Redis broker, the test PostgreSQL database and the fake provider. Then verify that a published task is consumed and processed.

The `celery_worker` fixture from `celery[pytest]` builds its own throwaway app. To exercise NotifyX's routes and settings, wrap the helper that fixture uses, `start_worker`, around `config.celery.app`:

```python
# tests/integration/conftest.py
import pytest
from celery.contrib.testing.worker import start_worker

from config.celery import app as celery_app


@pytest.fixture
def notifyx_worker(transactional_db):
    """Embedded worker consuming NotifyX's real queues on the test broker."""
    with start_worker(
        celery_app,
        pool="solo",  # runs in-process; works on Windows too
        queues=["otp", "bulk", "maintenance"],
        perform_ping_check=False,
    ) as worker:
        yield worker
```

```python
# tests/integration/test_notification_flow.py
from tests.helpers import wait_for_status


def test_notification_is_sent_by_worker(
    notifyx_worker, auth_client, order_receipt_template, notification_payload, fake_provider
):
    response = auth_client.post("/api/v1/notifications/", notification_payload, format="json")

    notification = wait_for_status(response.data["id"], "SENT", timeout=10)

    assert fake_provider.sends_for(notification.id) == 1
    assert notification.queued_at <= notification.processing_started_at <= notification.sent_at
```

`wait_for_status()` polls the database with a bounded timeout. It's the only acceptable wait in integration tests.

## 11. Reliability and failure testing

Failures are simulated deliberately. In-process faults come from `FakeProvider` modes and patched dependencies; infrastructure faults (stopping Redis, killing a worker) are scripted chaos runs on the compose stack (§13, scenario D).

**FakeProvider fault modes** (configured per test or via `FAKE_PROVIDER_*` settings): `latency_ms`, `transient_rate`, `permanent_rate`, `mode="timeout"` and `mode="accept_then_timeout"`. Sends are recorded per notification ID: in memory when the worker runs in the test process, and in a Redis hash (`fake:sends`) when workers run in separate containers (e2e and load tests), so duplicates can be counted across processes.

| Scenario | How it's injected | Expected result | File |
|---|---|---|---|
| Redis unavailable at publish | Publish call patched to raise a connection error | Notification stays `PENDING`; outbox event remains unpublished; the relay publishes it once the broker works again | `test_broker_outage.py` |
| Email provider timeout | `mode="timeout"` | Attempt recorded as `TRANSIENT_ERROR`; retry scheduled | `test_provider_failures.py` |
| Provider returns a temporary error | `transient_rate=1.0` for the first N calls | Retries with exponential backoff (countdowns grow, never exceed the cap); `SENT` after recovery | `test_retries.py` |
| Retries exhausted | Transient errors on every call | `FAILED` + `DeadLetter(RETRIES_EXHAUSTED)`; nothing stuck | `test_retries.py` |
| Provider permanently rejects | `permanent_rate=1.0` | Exactly one attempt; `FAILED`; no endless retries | `test_provider_failures.py` |
| Worker crashes mid-task | Row left in `PROCESSING` with `processing_started_at` older than the lease, then the task is redelivered (real crash: scenario D) | Task reclaimed after the lease and processed; with `acks_late` the unacknowledged message is redelivered | `test_duplicate_processing.py` |
| Same job received twice | Task executed twice for the same notification | One provider send; the second run is a no-op | `test_duplicate_processing.py` |
| **Provider accepted, but we timed out** | `mode="accept_then_timeout"`: the fake records the send, then raises a timeout | The retry sends again: 2 sends recorded, final status `SENT`, both attempts visible. This **known at-least-once limitation** is asserted and documented, never hidden | `test_provider_failures.py` |
| OTP expires before the worker sends | Delivery key expired with `PEXPIRE` before the task runs | `CANCELLED`; no send | `test_retries.py` |
| Invalid webhook | Bad signature, foreign cert URL, unknown topic | `403`; nothing stored | `security/test_webhook_security.py` |
| Expired OTP | Challenge keys expired with `PEXPIRE` | Verify → `otp_expired` | `security/test_otp_security.py` |
| Too many OTP attempts | 5 wrong codes, also sent in parallel | `otp_attempts_exceeded`; challenge deleted; never more than 5 evaluated | `security/test_otp_security.py` |

## 12. Security testing

NotifyX handles login codes, so security tests are mandatory for every phase that touches OTP, auth or webhooks.

| Requirement | How it's tested | File |
|---|---|---|
| OTP never appears in application logs | Run send → deliver → verify with `caplog`; assert the code is absent from every captured record | `test_otp_security.py` |
| OTP never stored as plaintext | Scan every key and value in Redis test databases 10–12, every `Notification`, `NotificationAttempt` and `OutboxEvent` row, and captured broker messages | `test_otp_security.py` |
| OTP expires after the configured TTL | Short test TTL; key TTL asserted; expired challenge fails verification | `test_otp_security.py` |
| Older OTPs invalid after replacement | Second send → first code fails; first notification `CANCELLED` if unsent | `test_otp_security.py` |
| Brute force restricted | Attempt limit holds under parallel guesses | `test_otp_security.py` |
| Resend limits work | Cooldown and hourly cap return `429` with `Retry-After` | `api/test_otp_api.py` |
| OTP generated with `secrets` | `secrets.randbelow` patched and asserted; ruff rule `S311` forbids `random` for security | `unit/test_otp.py` |
| Clients can't access other clients' data | Every endpoint × another client's resource → `404` | `test_api_permissions.py` |
| Webhook signatures verified | Valid passes; tampered body, `http://` or non-AWS cert URL, unknown topic → `403` | `test_webhook_security.py` |
| Secrets not exposed in API responses | No response contains the raw key, key hash, OTP, OTP hash or Fernet token; `500` responses contain no traceback | `test_secrets_exposure.py` |
| Templates can't execute untrusted code | Payloads such as `{{ ''.__class__.__mro__ }}` and `{{ cycler.__init__.__globals__ }}` raise a sandbox error → `400` | `test_template_sandbox.py` |

## 13. Performance and load testing

pytest is for correctness; **Locust** generates realistic concurrent traffic. Load tests run against the local compose stack with `EMAIL_PROVIDER=fake` (100 ms simulated latency). They never run through SES (sandbox: 200 messages per 24 hours).

| Scenario | Load | Workers | Question answered |
|---|---|---|---|
| **0 — Baseline** | 100 OTP requests, no bulk traffic | Dedicated `otp` + `bulk` pools | How fast are OTPs on an idle system? |
| **A — Isolation** | 10,000 bulk emails + 100 OTP requests | Dedicated `otp` + `bulk` pools | Does bulk traffic slow OTPs when pools are separate? |
| **B — Control** | 10,000 bulk emails + 100 OTP requests | One shared pool consuming both queues | What happens *without* isolation? |
| **C — API latency** | Ramp request rate | — | API p50/p95/p99 as load grows |
| **D — Faults** | Scenario A + Redis stopped 60 s / worker killed / 20% transient errors | Dedicated pools | Nothing lost; recovery time; duplicates |

The key comparisons are **0 vs A** (does bulk traffic affect OTP latency?) and **A vs B** (do dedicated worker pools cause the difference?).

**What we measure**

| Measure | Source |
|---|---|
| API response time p50 / p95 / p99 | Locust statistics |
| OTP queue waiting time | `processing_started_at − queued_at` (DB clock) |
| OTP delivery processing latency | `sent_at − created_at` |
| Bulk worker throughput | `SENT` count per second over the run window |
| Failed and retried jobs | `NotificationAttempt` outcomes, `DeadLetter` count |
| Duplicate notification count | FakeProvider send records (`fake:sends`) |
| CPU and memory usage | `docker stats` sampled every 5 s per container |

**Rules for a valid run:** same machine and settings across scenarios; fixed worker concurrency; each scenario run at least 3 times and the median reported; hardware, configuration, commands and raw numbers recorded in `documentation/benchmarks.md`.

> The workload above is an illustrative plan, not measured results. Nothing is claimed until a recorded run exists.

**Chaos commands for scenario D:**

```bash
docker compose stop redis && sleep 60 && docker compose start redis    # broker outage
docker compose kill worker-bulk && docker compose up -d worker-bulk     # worker crash
```

## 14. Regression testing

- The **entire pytest suite is the regression suite**. It runs in CI on every push and pull request.
- Every bug fix starts with a test that reproduces the bug and fails. That test stays forever.
- Before a phase is marked done, run the full suite, not just the new tests.
- Tests are never deleted, skipped or weakened to get a green build ([rules.md §2.4](rules.md#24-never)).

## 15. Commands

| Command | Purpose |
|---|---|
| `docker compose up -d postgres redis` | Start the services the tests need |
| `pytest` | Run all tests (e2e auto-skipped unless `E2E_BASE_URL` is set) |
| `pytest tests/unit/` | Run unit tests |
| `pytest tests/api/` | Run API tests |
| `pytest tests/integration/` | Run integration tests |
| `pytest tests/security/` | Run security tests |
| `pytest tests/reliability/` | Run reliability tests |
| `E2E_BASE_URL=http://localhost:8000 pytest tests/e2e/` | Run end-to-end tests against the compose stack |
| `pytest -m "not slow"` | Skip slow tests |
| `pytest -v` | Detailed test output |
| `pytest --lf` | Re-run previously failing tests |
| `pytest --reuse-db` | Keep the test database between local runs |
| `pytest --cov=apps --cov-report=term-missing` | Coverage report |
| `coverage report --include="apps/otp/*" --fail-under=90` | OTP coverage gate (after a coverage run) |
| `locust -f load_tests/locustfile.py` | Load tests (see `load_tests/README.md`) |
| `ruff check . && ruff format --check .` | Lint and format check |

Typical use while building:

```bash
pytest tests/unit/test_otp.py -v                       # after implementing OTP helpers
pytest tests/api/test_notification_api.py -v           # after the notification API
pytest --cov=apps --cov-report=term-missing            # before marking a phase done
```

## 16. CI pipeline (GitHub Actions)

```mermaid
flowchart LR
    A["1 · Push or<br/>pull request"] --> B["2 · Install<br/>dependencies"]
    B --> C["3 · Start PostgreSQL<br/>and Redis services"]
    C --> D["4 · Unit, API, integration,<br/>security, reliability tests"]
    D --> E["5 · Coverage report<br/>and gates"]
    E --> F["6 · Ruff lint<br/>and format check"]
    F --> G["7 · Migration check<br/>and Docker build"]
    G --> H["All checks passed<br/>→ ready for review"]
```

In the workflow file, Ruff runs right after installation so style failures fail fast; all seven steps remain required.

```yaml
# .github/workflows/ci.yml
name: ci
on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:17
        env:
          POSTGRES_DB: notifyx_db
          POSTGRES_USER: postgres
          POSTGRES_PASSWORD: postgres
        ports: ["5432:5432"]
        options: >-
          --health-cmd "pg_isready -U postgres"
          --health-interval 5s --health-timeout 5s --health-retries 10
      redis:
        image: redis:7.4
        ports: ["6379:6379"]
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 5s --health-timeout 5s --health-retries 10
    env:
      DJANGO_SETTINGS_MODULE: config.settings.test
      SECRET_KEY: ci-only-not-secret
      POSTGRES_DB: notifyx_db
      POSTGRES_USER: postgres
      POSTGRES_PASSWORD: postgres
      POSTGRES_HOST: localhost
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: "3.14"
          cache: pip
      - run: pip install -r requirements/development.txt
      - run: ruff check . && ruff format --check .
      - run: python manage.py makemigrations --check --dry-run
      - run: python manage.py spectacular --fail-on-warn --file /tmp/schema.yml
      - run: pytest --cov=apps --cov-report=term-missing --cov-report=xml --cov-fail-under=80
      - run: coverage report --include="apps/otp/*" --fail-under=90
      - run: docker build -t notifyx:ci .
```

An end-to-end job (`docker compose up -d`, then `pytest tests/e2e/` with `E2E_BASE_URL`) is added in Phase 6. Example of what CI catches: someone changes OTP verification and breaks expiry handling; `test_otp_security.py` fails and the PR can't merge.

## 17. Quality targets

| Area | Target | Enforced by |
|---|---|---|
| Overall code coverage | **≥ 80%** of `apps/` | `--cov-fail-under=80` in CI |
| Critical OTP logic | **90–100%** of `apps/otp/` | `coverage report --include="apps/otp/*" --fail-under=90` |
| API validation | All cases in §8 | Review checklist |
| Authentication and permissions | All scenarios in §12 | `tests/security/` |
| Retry and failure handling | All scenarios in §11 | `tests/reliability/` |
| Database transaction behavior | Explicit `transaction=True` integration tests | `tests/integration/test_outbox.py` |
| Celery processing | Unit (mocks) **and** real worker tests | `tests/unit/test_tasks.py`, `tests/integration/test_celery_worker.py` |
| Performance | Documented benchmarks | `documentation/benchmarks.md` |

The coverage gates apply from Phase 6. Earlier phases still report coverage and shouldn't let it drop.

## 18. Phase-by-phase testing plan

| Phase | Testing performed | Main test files |
|---|---|---|
| 1 — Django APIs | Unit + API | `unit/test_email_renderer.py`, `unit/test_state_machine.py`, `unit/test_validators.py`, `api/test_authentication.py`, `api/test_notification_api.py`, `api/test_template_api.py`, `security/test_api_permissions.py`, `security/test_template_sandbox.py` |
| 2 — Celery and Redis | Unit + integration | `unit/test_tasks.py`, `integration/test_celery_worker.py`, `integration/test_notification_flow.py` |
| 3 — OTP | Unit + API + security | `unit/test_otp.py`, `api/test_otp_api.py`, `integration/test_otp_store.py`, `security/test_otp_security.py` |
| 4 — Reliability | Integration + failure injection | `unit/test_retry_policy.py`, `unit/test_error_classification.py`, `integration/test_outbox.py`, `reliability/*` |
| 5 — Monitoring | API + webhook + integration | `unit/test_ses_events.py`, `api/test_webhook_api.py`, `api/test_analytics_api.py`, `integration/test_provider_webhook.py`, `security/test_webhook_security.py` |
| 6 — Production readiness | Full regression + e2e + load + CI/CD | `e2e/*`, `load_tests/locustfile.py`, `.github/workflows/ci.yml` |

## 19. Test-driven development

Every new behavior follows this loop:

1. Write a test for the feature.
2. Run it and watch it fail, for the expected reason.
3. Implement the feature.
4. Run the test again and make it pass.
5. Refactor the code.
6. Run the complete regression suite.

Example: before implementing OTP expiry, write the test proving that an expired OTP cannot be verified and is never delivered. Then implement expiry until it passes.

## 20. References

- [Django — Testing tools](https://docs.djangoproject.com/en/stable/topics/testing/tools/)
- [pytest-django documentation](https://pytest-django.readthedocs.io/)
- [Django REST framework — Testing](https://www.django-rest-framework.org/api-guide/testing/)
- [Celery — Testing with Celery](https://docs.celeryq.dev/en/stable/userguide/testing.html)
- [pytest-cov documentation](https://pytest-cov.readthedocs.io/)
- [pytest-mock documentation](https://pytest-mock.readthedocs.io/)
- [Locust documentation](https://docs.locust.io/)
