# Load tests

Locust scenarios for NotifyX arrive in Phase 6 (`locustfile.py`, scenarios 0 and A–D;
see [phases.md](../documentation/phases.md), task 6.3).

Rules:

- Run only against the local compose stack, with `EMAIL_PROVIDER=fake`. Never load-test through SES.
- Record every run (hardware, configuration, commands, raw numbers) in
  `documentation/benchmarks.md`. Don't claim numbers from anywhere else.

## Phase 2 isolation check

`isolation_check.py` queues 1,000 standard emails, then 10 OTPs (real challenges through the
OTP service since Phase 3), and prints how long the OTPs waited while the bulk backlog was
still draining (phases.md task 2.5). It is a smoke check: note the numbers, don't claim them.

```bash
WORKER_EMAIL_PROVIDER=fake FAKE_PROVIDER_LATENCY_MS=500 docker compose up -d --build worker-otp worker-bulk
python load_tests/isolation_check.py            # options: --bulk 1000 --otp 10
docker compose up -d worker-otp worker-bulk      # back to Mailpit
```

It uses the development database (client `isolation-check`, 1,010 rows per run) and refuses
to run when `DEBUG` is off.

## Monitoring (Phase 5)

Prometheus, Grafana and celery-exporter are optional compose services:

```bash
docker compose --profile monitoring up -d
```

Grafana: http://localhost:3030 (`GRAFANA_PORT`; user `admin`, password `GRAFANA_ADMIN_PASSWORD`), dashboard
"NotifyX Overview". Prometheus: http://localhost:9090. Both listen on 127.0.0.1 only.
Prometheus reads the API's metrics from `host.docker.internal:8001/metrics`, so run the API
with `python manage.py runserver 8001` or change `docker/prometheus/prometheus.yml`.

## Phase 4 reliability checks

`reliability_check.py` creates a batch of standard emails, waits until each has a final
status, and reports statuses, attempts, dead letters and how often the fake provider accepted
each email (duplicates). The fault is injected from outside while it runs. Checks, not
benchmarks: note the numbers, don't claim them.

The four background services must run on the fake provider. Every `docker compose up` of one
check needs the same variables, or the containers are recreated with other values.

```bash
export WORKER_EMAIL_PROVIDER=fake FAKE_PROVIDER_LATENCY_MS=100
docker compose up -d --build worker-otp worker-bulk outbox-relay beat
python load_tests/reliability_check.py run --count 1000      # prints the run ID and a report
python load_tests/reliability_check.py report --run <run id> # the same report again, later
```

| Criterion (phases.md, Phase 4) | Extra worker variables | While `run` is going |
|---|---|---|
| 1. Redis outage | none; `run --rate 20` so creating spans the outage | `docker compose stop redis`, 60 s later `docker compose start redis` |
| 2. Worker crash | `STALE_QUEUED_SECONDS=60 RETRY_BACKOFF_MAX_SECONDS=30` (else lost tasks wait 15 minutes) | `docker kill notifyx-worker-bulk-1`, then `docker compose up -d worker-bulk` |
| 3. Transient failures | `FAKE_PROVIDER_TRANSIENT_RATE=0.2`; `run --expect final --timeout 1700` | nothing |
| 4. Permanent error | `FAKE_PROVIDER_PERMANENT_RATE=1`; `run --expect all-failed` | nothing |
| 5. Dead-letter replay | `FAKE_PROVIDER_MODE=timeout RETRY_BACKOFF_MAX_SECONDS=2`; `run --expect all-failed` | afterwards, with healthy workers: `python manage.py replay_dead_letters --reason RETRIES_EXHAUSTED --since <start time>`, then `report` |
| 6. Idempotency-Key | none | `python load_tests/reliability_check.py idempotency` instead of `run` |
| 7. Accepted, then timeout | `FAKE_PROVIDER_MODE=accept_then_timeout RETRY_BACKOFF_MAX_SECONDS=5` | nothing; the report counts the duplicates |

Afterwards, in a new shell (without those variables), put the services back on the `.env`
provider:

```bash
docker compose up -d worker-otp worker-bulk outbox-relay beat
```

`run` sends one email first and stops unless a worker handled it with the fake provider, so
a batch can't reach a real provider by mistake. It uses the development database (client
`reliability-check`) and refuses to run when `DEBUG` is off.
