# NotifyX — Project Memory

| | |
|---|---|
| **Purpose** | Living record of NotifyX's current state, decisions and work history |
| **Last updated** | 2026-11-20 |
| **Last repository scan** | 2026-11-20 10:43 IST |
| **Update rule** | After every request: [rules.md §2.6](rules.md#26-project-memory-documentationmemorymd) |
| **Related docs** | [prd.md](prd.md) · [architecture.md](architecture.md) · [rules.md](rules.md) · [phases.md](phases.md) · [testing-strategy.md](testing-strategy.md) · [NotifyX_Project_Overview.md](NotifyX_Project_Overview.md) |

> This file is written **last** in every request. Its modification time is the baseline for the next manual-change scan.

---

## 1. Current status

| Item | State |
|---|---|
| Stage | Planning complete; implementation not started |
| Active phase | None yet. Next: Phase 1, Core notification service |
| Phase progress | All six phases ⬜ Not started ([phases.md](phases.md#progress)) |
| Code | Django scaffold only, not yet restructured (see §2) |
| Tests | None yet; the test foundation is Phase 1 task 1.2 |
| CI | Not set up (Phase 6) |

## 2. Repository snapshot

As of the scan on 2026-11-20 10:43 IST (excluding `.git/`, `venv/`, `__pycache__/`).

```text
notifyX/                              # repository root (contains .git)
├── .gitignore
├── documentation/
│   ├── NotifyX_Project_Overview.md   # source overview (read-only)
│   ├── prd.md
│   ├── architecture.md
│   ├── rules.md
│   ├── phases.md
│   ├── testing-strategy.md
│   └── memory.md                     # this file
└── notifyX/                          # Django project dir (to be flattened in Phase 1)
    ├── manage.py
    ├── requirements.txt              # pip freeze; includes channels; psycopg and python-decouple unpinned
    ├── .env                          # secrets: never read or committed
    ├── .env.example
    ├── venv/                         # Python 3.14.5 virtualenv (gitignored)
    ├── notifyX/                      # settings.py, urls.py, wsgi.py, asgi.py
    └── notifications/                # stub app: index view, app_name "myapp", empty models
```

**Progress toward the target layout** ([architecture.md §12.2](architecture.md#122-current-state--target)):

| Step | State |
|---|---|
| 1. Move the project to the repo root; `.venv/` at root | ⬜ |
| 2. Rename `notifyX/notifyX/` → `config/` | ⬜ |
| 3. Split settings into `base` / `development` / `test` / `production` | ⬜ Single `settings.py` selected by `DJANGO_ENV` |
| 4. Move the app to `apps/notifications/`; `/api/v1/notifications/` route | 🟨 Route already `api/v1/notifications/` (manual change); app not moved; stub view and `app_name = "myapp"` still present |
| 5. Split requirements; pin versions; remove `channels` | ⬜ |
| 6. `pytest.ini`, `tests/` layer folders, `load_tests/` | ⬜ |

**Scaffold stack:** Python 3.14.5 · Django 6.0.1 · DRF 3.18.3 · Celery 5.7.0 · redis-py 8.1.0 · psycopg (binary, unpinned) · python-decouple (unpinned). `TIME_ZONE = "Asia/Kolkata"`, `USE_TZ = True`; PostgreSQL configured from environment variables.

## 3. Key decisions

Architecture decisions D1–D15 are in [architecture.md §15](architecture.md#15-decision-log). Decisions made in conversation:

| Date | Decision | Recorded in |
|---|---|---|
| 2026-11-19 | Planning docs created: PRD, architecture, rules, phases | `documentation/` |
| 2026-11-19 | Planning docs live in `documentation/` (moved there by the user) | architecture.md §12.1 |
| 2026-11-19 | AI assistants never run git commands, unless the user asks for that specific request and approves it | rules.md §2.5 |
| 2026-11-19 | Testing: pytest + pytest-django; DRF `APIClient`; pytest-mock; pytest-cov; factory-boy; `celery[pytest]`; Locust; Ruff; GitHub Actions. Layers: unit, API, integration, security, reliability, e2e, performance, regression. Coverage ≥ 80% overall, ≥ 90% OTP. TDD. | testing-strategy.md, rules.md §10 |
| 2026-11-20 | `memory.md` is updated after every request, including manual changes found by scanning the repository | rules.md §2.6 |

## 4. Open questions and pending confirmations

**Proposed in the planning docs, not yet explicitly confirmed by the user:**

1. Restructure the scaffold to the target layout (architecture.md §12.2) as Phase 1 task 1.1.
2. `requirements.txt` changes: remove `channels`, pin `psycopg` and `python-decouple`, split into `base` / `development` / `production`.
3. App label `email_templates` instead of the overview's `templates` (D11).
4. OTP protection design: HMAC hash for verification plus a Fernet-encrypted delivery copy in Redis; broker messages carry IDs only (D6).
5. Additions beyond the overview: `DeadLetter` model (D8), `Idempotency-Key` header (FR-2.3), SES `notification_id` tag (D12).
6. Whether to add testing notes to `NotifyX_Project_Overview.md`. It was left untouched because rules.md treats it as read-only.
7. Whether to add a `CLAUDE.md` that points AI assistants to `rules.md`, `memory.md` and `phases.md`.

**Product open questions:** see [prd.md §13](prd.md#13-open-questions) (third queue, retention, cloud target, suppression list, List-Unsubscribe).

## 5. Next steps

1. Get the user's go-ahead on §4 items 1–5.
2. Phase 1 task 1.1: restructure the scaffold (finish step 4; do steps 1–3, 5 and 6).
3. Phase 1 task 1.2: test foundation (`pytest.ini`, `config/settings/test.py`, `tests/` layout, fixtures) before any feature code.

## 6. Work log

Newest first. Changes found by the repository scan are marked **Manual change (detected by scan)**.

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
