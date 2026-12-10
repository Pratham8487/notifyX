# NotifyX — Engineering Rules and AI Boundaries

| | |
|---|---|
| **Applies to** | Every contributor: humans and AI coding assistants |
| **Last updated** | 2026-12-10 |
| **Related docs** | [prd.md](prd.md) · [architecture.md](architecture.md) · [phases.md](phases.md) · [memory.md](memory.md) |

**MUST / MUST NOT** are hard rules. **SHOULD** rules may be broken only with a stated reason in the PR or chat. If a rule conflicts with a request, stop and ask; do not quietly pick one.

---

## 1. Golden rules

1. **Follow the current phase.** Build only what [phases.md](phases.md) lists for the active phase. No features from later phases, and none outside the PRD.
2. **PostgreSQL is the source of truth** for notification state. Never use Celery results or Redis for status.
3. **The API never calls the email provider** (from Phase 2 onward).
4. **OTP codes never exist in plaintext** in Redis, PostgreSQL, broker messages, logs, error messages or API responses.
5. **Every status change goes through `services.transition()`.** Never assign `notification.status = …` directly.
6. **Every task is idempotent.** Assume any task can run twice.
7. **No network calls inside `transaction.atomic()`.** Publish with `transaction.on_commit`.
8. **Test files are temporary.** An AI assistant may create test files to check its work during a request. Before the request ends, it runs them, deletes them, and shows their output in the chat reply. A test file never outlives the request that created it.
9. **No unmeasured claims.** Performance numbers come only from recorded runs in `documentation/benchmarks.md`.
10. **When unsure, ask.** State assumptions explicitly; never guess at security, data model or API-contract decisions.
11. **No git commands.** AI assistants run git only when the user specifically asks, with permission, for that one request (§2.5).
12. **Keep `memory.md` current.** After every request, record your changes in [memory.md](memory.md), and also any manual changes found by scanning the repository (§2.6). This update is pre-approved: never ask the user for permission first.
13. **Follow the response style.** Every response follows §2.7: short, simple words, points and tables, Hinglish in chat, English in the repo, no em-dashes.

## 2. AI assistant boundaries

### 2.1 Working protocol

Before writing code:

1. Read [memory.md](memory.md), then run the manual-change scan (§2.6) so you work from the repository's real state. Read the active phase in [phases.md](phases.md) and the related sections of [architecture.md](architecture.md).
2. Restate the task and list the files you expect to touch.
3. Check existing code for a pattern to follow before inventing a new one.

While working, make the smallest change that does the task. Don't refactor unrelated code.

Before reporting done:

- Run `ruff check .` and `ruff format --check .` (and `python manage.py makemigrations --check` if models changed).
- Report exactly what ran and the actual results, including failures. "Should work" is not a result.
- Tick a checkbox in [phases.md](phases.md) only when its acceptance criteria are met.
- Update [memory.md](memory.md) as the **last** step (§2.6).

### 2.2 Allowed without asking

- Read code and docs (except secret files; see 2.4).
- Implement tasks of the **active phase** as specified in these docs.
- Run linters, `makemigrations` for models you changed, and local `docker compose` commands.
- Fix lint and type errors in files you touched.
- Update phase checkboxes per 2.1.
- **Update `documentation/memory.md` (§2.6).** Never ask the user for permission before updating it, in any permission mode, including manual (approval) mode.

### 2.3 Ask first

| Action | Why |
|---|---|
| Adding, removing or upgrading **any dependency** | Supply chain, Python 3.14 / Django 6.0 compatibility |
| Changing the **public API contract** (paths, fields, status codes, error codes) | Clients depend on it |
| Changing a model that already has a **committed migration**, or squashing/deleting migrations | Data integrity |
| Changing **queue names, routing, retry policy or the state machine** | Core architecture (§6 and §9 of architecture.md) |
| Any change to **security-sensitive code**: OTP, API-key auth, webhook verification, crypto, tenant scoping | Easy to weaken by accident |
| Starting work from a **later phase** | Scope control |
| **Deleting** files or directories, or moving them outside the planned restructure | Irreversible |
| Anything touching **AWS** (creating resources, real SES sends, IAM) | Costs money, affects reputation |
| Editing decisions in `prd.md` or `architecture.md` | Propose the edit and its reason instead |
| Running load tests against anything except the local stack | Could hit real services |

### 2.4 Never

- Read, print, copy or commit `.env` or any real secret; never hardcode keys, passwords or tokens. Use `.env.example` with placeholders.
- Send email to real addresses outside the verified test list.
- Log or print OTP codes, API keys, `Authorization` headers, Fernet tokens or template context values.
- Use `--no-verify`, or skip CI or pre-commit hooks.
- Fabricate benchmark numbers, test results or resume claims, or claim "exactly-once delivery".
- Add a second web framework, a different broker, or Django's `django.tasks`.
- Swallow exceptions (`except: pass`, `except Exception: pass`).
- Run destructive DB commands (`flush`, `migrate <app> zero`, `DROP`, `TRUNCATE`) against anything but a disposable local database.
- Modify `NotifyX_Project_Overview.md`; it is the source reference.
- Run any `git` command, except as allowed in §2.5.

### 2.5 Git commands

- **Do not use git commands.** This includes read-only ones such as `git status`, `git log`, `git diff`, `git show` and `git branch`, as well as anything that changes the repository (`add`, `commit`, `push`, `pull`, `checkout`, `switch`, `merge`, `rebase`, `reset`, `stash`, `tag`, `clean`).
- **Only exception:** the user specifically asks for a git operation. Then:
  1. state the exact command(s) you intend to run;
  2. wait for the user's permission;
  3. run only those command(s), for that specific request.
- Permission covers **that one request only**. It does not carry over to later tasks, and it does not extend to related git commands the user didn't ask for.
- To learn what changed, read the files directly or ask the user, rather than reaching for git.

### 2.6 Project memory (`documentation/memory.md`)

[memory.md](memory.md) is the project's running record: current status, repository snapshot, decisions, open questions, next steps and a dated work log. It must always match the repository.

**After every request, AI assistants MUST update `memory.md`.** The update is pre-approved by the user. Never ask for permission before writing `memory.md`, in any permission mode, including manual (approval) mode. (Claude Code may still show its own tool-approval prompt unless a permission allow rule for this file is added to its settings; the user deferred that on 2026-11-20.)

1. **Record your own changes.** Add a work-log entry (newest first) covering:
   - the date and what was asked;
   - files created, modified, moved or deleted (as links);
   - decisions made;
   - commands and tests run, with their actual results;
   - anything left open.
2. **Record manual changes.** Scan the repository (below) for changes made outside the assistant that `memory.md` doesn't yet describe. Record them in the same entry, marked **"Manual change (detected by scan)"**.
3. **Update the affected sections:** current status, repository snapshot, decisions, open questions, next steps, and the **Last updated** / **Last repository scan** fields.
4. **Write `memory.md` last**, after every other file change in the request. Its modification time is the baseline for the next scan.

A request that only answers a question still runs the scan and updates **Last repository scan**. It adds a log entry only if a decision was made or the scan found changes.

**How to scan (no git; see §2.5).** Run the scan at the **start** of the request, before making your own changes, so every hit is a manual change.

- **New or edited files:** from the repository root, list files modified after `memory.md` was last written:

  ```bash
  find . -type f -newer documentation/memory.md \
    -not -path "./.git/*" -not -path "*/venv/*" -not -path "*/.venv/*" \
    -not -path "*/__pycache__/*" -not -name "*.pyc" -not -name ".env"
  ```

- **Moved or deleted files:** compare the current file tree with the *Repository snapshot* section of `memory.md`.
- **Inspect each hit:** open the changed file (never `.env` or another secret file) and summarize the change in a line or two. If its purpose is unclear, record what changed and ask the user.
- **Nothing found:** write "Scan: no manual changes" in the entry.

**Content rules**

- Facts only: what changed and why. No secrets, OTP codes, API keys or `.env` values; no large code dumps.
- Never rewrite or delete past entries; correct a mistake with a new entry.
- If `memory.md` and the repository disagree, the repository is the truth: fix `memory.md` and log the discrepancy.

### 2.7 Response style

Apply this to every response: code, explanation and discussion.

| Rule | Meaning |
|---|---|
| Get to the point | Skip extra background. |
| No over-explaining | Explain only what is needed. |
| Simple words | Use easy words. Avoid heavy jargon. |
| Hinglish in chat | Chat replies use a Hindi + English mix. |
| English in the repo | Every file in the repository stays in English, including the docs and `memory.md`. |
| No long paragraphs | Break the answer into short pieces. |
| Points and tables | Use bullets or tables. |
| Proper spacing | Leave space between lines. Do not pack text together. |
| Crisp | Say only what is needed. |
| No em-dashes | Do not use the em-dash character (U+2014). Use a comma or a period. |

## 3. Tech stack: use and avoid

### 3.1 Approved

| Concern | Use | Notes |
|---|---|---|
| Web / API | Django 6.0.x + DRF 3.18.x | Already installed |
| Settings | python-decouple | Already in use; read env **only** in `config/settings/` |
| DB driver | psycopg 3 (`psycopg[binary]`) | Pin exact version |
| Tasks | Celery 5.7.x on Redis | JSON serializer only |
| Redis client | redis-py 8.x | Use `apps/core/redis.py` factories |
| Cache | Django's built-in `RedisCache` backend | No `django-redis` |
| API rate limits | `apps.clients.throttles.ClientRateThrottle` (redis-py fixed window, architecture D18) | Set `throttle_scope` on every client-facing view |
| Filtering | django-filter | For list endpoints |
| Email templates | Jinja2 `SandboxedEnvironment` | `autoescape=True`, `StrictUndefined` |
| Crypto | stdlib `secrets`, `hmac`, `hashlib`; `cryptography` (Fernet, X.509) | No hand-rolled crypto |
| AWS | boto3: `sesv2` client to send, `sns` to confirm subscriptions | Never the legacy `ses` client |
| API docs | drf-spectacular | — |
| Logging | structlog | Via `apps/core/logging.py` |
| Metrics | prometheus_client (multiprocess), django-prometheus, celery-exporter container | — |
| WSGI server | gunicorn | — |
| Load testing | Locust | — |
| CI | GitHub Actions | — |
| Lint / format | ruff (+ optional mypy with django-stubs) | — |
| Dev mail | Mailpit (container) | — |
| Queue inspection | Flower | Dev only, never exposed publicly |

### 3.2 Avoid

| Don't use | Why | Use instead |
|---|---|---|
| `random` module for codes, keys or tokens | Not cryptographically secure | `secrets` |
| Celery `pickle` serializer | Remote code execution risk | JSON |
| Celery result backend / `django-celery-results` | Status lives in PostgreSQL | `Notification` model |
| `django-celery-beat` | Database scheduler not needed | Static `beat_schedule` in settings |
| `channels` (removed in Phase 1) | No WebSockets in scope | Don't add it back |
| Django 6 `django.tasks` | No production worker backend; Celery is the decision | Celery |
| FastAPI, Flask or any second web framework | Overview decision | DRF |
| RabbitMQ, Kafka, SQS | Out of scope; changes the design | Redis broker |
| SQLite | Need `SKIP LOCKED`, JSONB, partial indexes | PostgreSQL everywhere |
| `jinja2.Environment` / `jinja2.Template` directly | Server-side template injection | `apps.email_templates.rendering` |
| Django template engine for emails | Stack decision | Jinja2 sandbox |
| `drf-yasg` | Swagger 2.0 only | drf-spectacular |
| `django-environ`, scattered `os.environ` | Already standardized | python-decouple in settings |
| `requests` / raw HTTP to AWS | Signing and retry handled by SDK | boto3 |
| `datetime.now()`, `datetime.utcnow()` | Naive or deprecated | `django.utils.timezone.now()` or DB `Now()` |
| `time.sleep()` inside tasks for retries | Blocks a worker slot | `self.retry(countdown=…)` |
| `print()` | Unstructured, unredacted | structlog logger |
| DRF `TokenAuthentication` | Tied to Django users | `ApiKeyAuthentication` |
| `CELERY_TASK_ALWAYS_EAGER` / `task_always_eager` | Runs tasks inside the API process, skipping the broker, serialization and routing | A real Celery worker |

### 3.3 Dependency policy

- Pin **exact** versions in `requirements/*.txt` (`==`). The current `psycopg[binary]` and `python-decouple` lines are unpinned; fix that during the Phase 1 restructure.
- A new dependency must support **Python 3.14 and Django 6.0**. Check before proposing it.
- Prefer the standard library or Django built-ins over a new package.
- Runtime dependencies go in `requirements/base.txt`; lint tooling in `requirements/development.txt`; server-only packages in `requirements/production.txt`.

## 4. Code organization

| Layer | Responsibility | Must not |
|---|---|---|
| `views.py` | Auth/permissions, call serializer, call service, return response | Contain business logic or queries beyond tenant scoping |
| `serializers.py` | Input validation, output shape | Create rows or trigger side effects |
| `services.py` | Business logic, transactions, status transitions | Import from `views` or `serializers` |
| `tasks.py` | Load by ID, call service, classify errors, retry | Contain business logic; accept model instances |
| `providers/*.py` | Talk to the email provider; raise `Transient`/`PermanentProviderError` | Touch the database |
| `models.py` | Fields, constraints, indexes, small properties | Network calls; complex `save()` overrides |

Conventions:

- **Tenant scoping:** every client-facing viewset extends `apps.core.viewsets.ClientScopedViewSet`, which filters by `request.auth`.
- **Enums:** `models.TextChoices`; stored values are UPPERCASE (`"PENDING"`). API inputs like `priority` accept lowercase and are normalized.
- **Constants live in one place:** queue names and routes in `apps/notifications/routing.py`; status transitions in `apps/notifications/enums.py`.
- **Type hints** on all public functions; services use keyword-only arguments after the first.
- **Docstrings** on services and tasks state their side effects (DB writes, Redis writes, external calls).
- **Size:** functions SHOULD stay under ~50 lines; split rather than nest.
- **Imports:** apps may import other apps' `models` and `services`, never their `views`.

## 5. Database rules

- Use `transaction.atomic()` for multi-row writes; use `select_for_update()` (with `skip_locked=True` for queue-like claims) when concurrent writers exist.
- Never make network calls (SES, Redis publish, HTTP) inside a transaction. Use `transaction.on_commit`, and catch exceptions inside the callback.
- Add an index for every filter used by a list endpoint or a maintenance query.
- Use `select_related` / `prefetch_related`; no N+1 queries in list endpoints.
- Use `bulk_create` / `bulk_update` for batches.
- Migrations: one per logical change, named (`makemigrations --name add_outbox_event`), reviewed before commit. Never edit an applied migration; data migrations are reversible.
- Store timestamps as UTC (`USE_TZ=True`). For lifecycle timestamps, prefer the database clock (`Now()`).
- Use UUIDs for public IDs; never expose sequential IDs.

## 6. Celery and queue rules

- Tasks take **IDs only** (`notification_id: str`), never model instances or secrets.
- Route by task name in `CELERY_TASK_ROUTES`. **Only the OTP service may enqueue to `otp`**; client input never selects a queue.
- Required settings (see architecture §9): JSON only, `task_acks_late=True`, `task_reject_on_worker_lost=True`, `task_ignore_result=True`, time limits set, `visibility_timeout` greater than the maximum retry countdown.
- Retry **only** transient errors, using `self.retry(countdown=retry.calculate_retry_delay(kind, n))`; never retry permanent errors; never retry unexpected exceptions blindly (dead-letter them).
- OTP tasks never retry past the OTP's expiry.
- Never call `.get()` on an `AsyncResult` (and never wait on another task) inside a task.
- Workers re-check state on start: if the notification isn't `QUEUED` (or a `PROCESSING` row past its lease), the task is a no-op.
- `beat` runs as exactly one instance.

## 7. Error handling

### 7.1 Exception hierarchy

```text
apps/core/exceptions.py
NotifyXError                         # base: .code, .message, .http_status, .details
├── NotFound                         # 404 not_found
├── IdempotencyConflict              # 409 idempotency_conflict
├── RateLimited                      # 429 rate_limited (.retry_after)
├── ServiceUnavailable               # 503 service_unavailable (Redis/DB down on a sync path)
├── TemplateError                    # 400 template_error (syntax, undefined variable)
├── InvalidTransition                # bug indicator; logged at ERROR, 500 if it reaches the API
└── OTPError
    ├── OTPInvalid                   # 400 otp_invalid (.attempts_remaining)
    ├── OTPExpired                   # 400 otp_expired (also used for "not found")
    └── OTPAttemptsExceeded          # 400 otp_attempts_exceeded

apps/providers/base.py
ProviderError(NotifyXError)
├── TransientProviderError           # retry
└── PermanentProviderError           # fail, no retry
```

### 7.2 API errors

- All errors pass through `apps.core.exceptions.exception_handler` and return the envelope in [architecture.md §10](architecture.md#10-api-design): `{"error": {"code", "message", "details", "request_id"}}`.
- Services raise domain exceptions; views don't catch them except to translate something unusual.
- `500` responses never include stack traces, SQL or internal messages; the `request_id` links to the log.
- Cross-tenant access returns `404`, not `403`.

### 7.3 Worker errors

| Exception | Action |
|---|---|
| `TransientProviderError`, `OperationalError`, `redis.ConnectionError`, timeouts | Record attempt → retry with backoff → dead-letter when exhausted |
| `PermanentProviderError`, `TemplateError` at render | Record attempt → `FAILED`; no retry |
| OTP delivery copy missing or expired | `CANCELLED`; no send |
| Anything else | Record attempt (`UNHANDLED_ERROR`) → `FAILED` + `DeadLetter` → log at ERROR with `exc_info` |

### 7.4 General rules

- Never use a bare `except:` or catch `BaseException`. Catch the narrowest exception that you can handle.
- Re-raise with context: `raise TransientProviderError(...) from exc`.
- Every external call has a timeout: SES connect 5 s / read 10 s (botocore `retries={"total_max_attempts": 1}`: one attempt in total, no retries inside botocore); SMTP 10 s; Redis socket 2 s; SNS certificate fetch 5 s.
- Fail fast at startup: missing required config (e.g. `OTP_HASH_SECRET` in production) or invalid relationships (retry cap ≥ visibility timeout) raise `ImproperlyConfigured`.
- Webhook view: return `200` only after the event is stored; `403` for bad signature or topic; `400` for malformed input; let transient DB errors surface as `500` so SNS retries.
- `on_commit` publish callbacks catch broker errors, log a WARNING and return. The outbox relay is the safety net.

## 8. Logging rules

- Get loggers with `structlog.get_logger(__name__)` (or `logging.getLogger(__name__)` with `extra={…}`, as the existing code does: both go through the same structlog chain). Event names are snake_case past-tense facts: `notification_created`, `email_send_failed`, `otp_verified`.
- Bind context instead of formatting strings: `log.info("email_sent", notification_id=..., provider=..., duration_ms=...)`.
- Always include `request_id` in the API and `task_id`, `notification_id` and `attempt` in workers (bound automatically by middleware and Celery signals).

| Level | Use for |
|---|---|
| DEBUG | Development detail; off in production |
| INFO | Lifecycle events: created, queued, sent, delivered |
| WARNING | Retries, throttling, invalid webhook signatures, fast-path publish failures |
| ERROR | Final failures, dead letters, unhandled exceptions |
| CRITICAL | Misconfiguration that prevents startup |

**Never log:** OTP codes or their hashes, API keys, `Authorization` headers, `SECRET_KEY`, Fernet tokens, template `context` values, rendered email bodies, or raw webhook payloads above DEBUG. Mask recipients (`j***@example.com`). The redaction processor is a safety net, not permission.

## 9. Security rules

- **OTP:** generate with `f"{secrets.randbelow(10**6):06d}"`. Hash with HMAC-SHA256 keyed by `OTP_HASH_SECRET` over `challenge_id:code`. Compare with `hmac.compare_digest`. Store the delivery copy only as Fernet ciphertext with a TTL. Single use. A new challenge invalidates the old one. Enforce attempt limits atomically (Lua `HINCRBY`). Never deliver after expiry.
- **API keys:** generated with `secrets.token_urlsafe(32)`, stored as SHA-256, compared in constant time, displayed once.
- **Templates:** render only through `apps.email_templates.rendering` (sandboxed, autoescaped, strict undefined).
- **Webhooks:** verify the SNS signature; accept `SigningCertURL` only over HTTPS from `sns.<region>.amazonaws.com`; check `TopicArn` against `SNS_ALLOWED_TOPIC_ARNS`; confirm subscriptions through boto3, never by fetching `SubscribeURL` blindly.
- **Secrets:** environment variables only; `.env` is gitignored; `.env.example` gets a placeholder for every new variable. AWS credentials come from the standard AWS chain or an IAM role.
- **Production:** `DEBUG=False`, HTTPS, HSTS, secure cookies (enforced in `production.py`); `/metrics`, `/admin/` and Flower are not publicly exposed.
- **PII:** collect only what's needed; mask in logs; purge raw provider payloads after 30 days.
- **Input limits:** `context` ≤ 32 KB; template bodies ≤ 256 KB; string fields have max lengths.

## 10. Style and tooling

- `ruff check` and `ruff format` are configured in `pyproject.toml`; line length 100; the `S` (flake8-bandit) rules are enabled, so e.g. `S311` flags `random` used for security.
- Naming: modules and functions `snake_case`; classes `PascalCase`; constants `UPPER_SNAKE`; URLs kebab-case nouns, plural (`/notifications/`).
- Tunables live in settings with env overrides; never hardcode magic numbers in services.
- Every new setting is added to `.env.example` and documented in [architecture.md §13](architecture.md#13-configuration).
- Commit messages follow Conventional Commits (`feat(otp): add verify endpoint`). Branch per phase task (`phase-3/otp-verify`). These conventions are for the user's own commits; AI assistants follow §2.5 and don't run git themselves.

## 11. Local environment notes

- **Windows:** run the Django API natively if you like (`.venv\Scripts\activate`), but run Celery workers, beat and the outbox relay in Docker. Celery's prefork pool doesn't support Windows; `--pool=solo` is only for single-task debugging.
- **SES sandbox:** only verified recipients and 200 messages per 24 hours. Use Mailpit for development and `FakeProvider` for load tests. Never load-test through SES.
- **Common commands**

```bash
docker compose up -d                              # start the stack (its postgres needs port 5432 free)
docker compose up -d postgres redis               # only the databases
docker compose up -d --build worker-otp worker-bulk   # Celery workers (rebuild after code changes)
python manage.py migrate
python manage.py create_api_client "demo-shop"
ruff check . && ruff format --check .
```

## 12. Claims and documentation honesty

From the overview: *"These are test targets, not results to claim before testing"* and *"We will only retain claims corresponding to features actually implemented and tested."*

- README and resume statements must point to a phase acceptance check or to a recorded run in `documentation/benchmarks.md`. Each run records hardware, configuration, commands and raw numbers.
- Describe delivery as **at-least-once with duplicate protection**, never exactly-once.
- If a target is missed, report the real number and the analysis. Don't tune the benchmark until it passes.
