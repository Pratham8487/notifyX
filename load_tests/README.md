# Load tests

Locust scenarios for NotifyX ([phases.md](../documentation/phases.md), task 6.3). Scenarios
0, A, B, C and D are in `locustfile.py`. The recorded runs are in
[benchmarks.md](../documentation/benchmarks.md).

Rules:

- Run only against the local compose stack, with `EMAIL_PROVIDER=fake`. Never load-test through SES.
- Record every run (hardware, configuration, commands, raw numbers) in
  `documentation/benchmarks.md`. Don't claim numbers from anywhere else.

## Locust runs (Phase 6.3)

| File | What it does |
|---|---|
| `setup_load_test.py` | Creates the client `load-test` and its template, writes a new API key to `load_tests/.api_key` (git-ignored, never printed) |
| `locustfile.py` | Sends the load through the HTTP API and reports the API's latency |
| `bench_stack.py` | Starts and stops the benchmark stack on 60% of the computer's cores; runs Locust in a container |
| `measure.py` | Reads the run from the database afterwards: queue wait, delivery time, throughput, retries, dead letters, duplicates |

Locust only sees the API's `202`. The email is sent later by a worker, so every run needs
both: Locust for the API, `measure.py` for the workers.

```powershell
# 1. Workers on the fake provider (the same variables for every `docker compose up` of a run)
$env:WORKER_EMAIL_PROVIDER="fake"; $env:FAKE_PROVIDER_LATENCY_MS="100"
docker compose up -d --build worker-otp worker-bulk outbox-relay beat

# 2. The API, with rate limits above the load (the defaults answer 429 past 100 requests/s)
$env:THROTTLE_RATE_NOTIFICATIONS="6000000/min"; $env:THROTTLE_RATE_OTP_SEND="6000000/min"
python manage.py runserver 8001

# 3. Once, and again whenever you want a fresh key
python load_tests/setup_load_test.py

# 4. One run, then its measurement (the run id is printed at the end of the Locust run)
locust -f load_tests/locustfile.py --scenario a --tier 1 --headless --csv load_tests/results/a
python load_tests/measure.py --run <run id> --json

# 5. Afterwards, in a new shell: workers back on the .env provider
docker compose up -d worker-otp worker-bulk outbox-relay beat
```

For the tiers and scenario `c`, replace step 2 with the API on gunicorn in Docker (stop
`runserver` first, both use port 8001):

```powershell
$env:THROTTLE_RATE_NOTIFICATIONS="6000000/min"; $env:THROTTLE_RATE_OTP_SEND="6000000/min"
docker compose up -d --build api
```

`API_WORKERS` (4) and `API_THREADS` (4) set its size. It holds up to workers x threads
database connections, next to those of the Celery pools: stay below PostgreSQL's
`max_connections` (100).

### The benchmark stack on 60% of the CPU (`bench_stack.py`)

A load test must not take the whole computer. `bench_stack.py` counts the logical cores,
gives the run 60% of them as hard Docker CPU limits and leaves the rest free. It is the
normal way to start a benchmark; the manual commands further down are what it runs.

```powershell
python load_tests/bench_stack.py plan     # print the budget only
python load_tests/bench_stack.py up       # compose PostgreSQL, migrations, fake provider, limits
python load_tests/bench_stack.py locust -- --scenario c --tier 0 -u 40 -r 20 --only-summary
python load_tests/bench_stack.py down     # back to the development stack
```

| 12 logical cores, 60% = 7.2 CPUs | CPUs |
|---|---|
| api (one gunicorn process per whole CPU, 2 threads each, no keep-alive) | 3.02 |
| worker-bulk | 1.8 |
| worker-otp | 0.58 |
| postgres | 1.08 |
| Locust (runs in a container) | 0.58 |

Redis, the relay and beat have no limit; they use a few percent of one core. `--share 0.5`
changes the 60%. On another machine the same shares apply to its own core count. The
limit holds the containers; what Windows and other programs already use comes on top.
`setup_load_test.py` and `measure.py` still run on the host, with the benchmark database's
address (below).

### Scenario D: fault runs

One fault per run, injected by `bench_stack.py`. `measure.py` then shows what was retried
and sent, what was dead-lettered or sent twice, and the publish delay (accepted until the
task reached the broker; anything later than a second went through the outbox relay or the
recovery task, not the fast path).

| Fault | Start the stack with | Run Locust with |
|---|---|---|
| 20% of the send attempts fail | `up --transient-rate 0.2 --retry-backoff-max 30` | `locust -- --scenario d ...` |
| Redis stopped for 30 s | `up --retry-backoff-max 30 --stale-queued 60` | `locust --fault redis --fault-for 30 -- --scenario d ...` |
| Bulk worker killed, back after 10 s | the same | `locust --fault worker --fault-for 10 -- --scenario d ...` |

```powershell
python load_tests/bench_stack.py up --retry-backoff-max 30 --stale-queued 60
python load_tests/bench_stack.py locust --fault redis --fault-after 20 --fault-for 30 -- --scenario d --tier 0 -u 40 -r 40 --only-summary
python load_tests/measure.py --run <run id> --json
```

`--retry-backoff-max` and `--stale-queued` shorten the waits (defaults 600 s and 900 s), so
a run ends in minutes. While Redis is down the API answers slowly (requests took up to 24 s
in a trial) and a request can fail; that is part of the result. The fault always ends: the
script starts the container again even if Locust stops early.

### The benchmark database

From a container, the PostgreSQL on the Windows host costs about 3 ms per round trip, and
one API request makes 14. `docker-compose.bench.yml` moves the app containers to the
compose `postgres` service (about 0.2 ms). It is a separate database with its own clients
and keys, published on 127.0.0.1:5433. Use the same shell for the whole run:

```powershell
$env:COMPOSE_FILE="docker-compose.yml;docker-compose.bench.yml"
$env:WORKER_EMAIL_PROVIDER="fake"; $env:FAKE_PROVIDER_LATENCY_MS="100"
$env:THROTTLE_RATE_NOTIFICATIONS="6000000/min"; $env:THROTTLE_RATE_OTP_SEND="6000000/min"
docker compose up -d postgres
docker compose run --rm migrate
docker compose up -d --build api worker-otp worker-bulk outbox-relay beat
```

The scripts that run on the host must reach the same database. In a second shell:

```powershell
$env:POSTGRES_HOST="127.0.0.1"; $env:POSTGRES_PORT="5433"
python load_tests/setup_load_test.py        # the key now belongs to the benchmark database
python load_tests/measure.py --run <run id>
```

Use `127.0.0.1`, not `localhost`: the port is published on IPv4 only, and with `localhost`
the connection first waits about two minutes on IPv6.

Back to development: a new shell (no `COMPOSE_FILE`), `docker compose up -d api worker-otp
worker-bulk outbox-relay beat`, `docker stop notifyx-postgres-1`, and `setup_load_test.py`
again if the development database needs a key.

With `--tier 0`, give `-r` (users started per second) as well as `-u`: without it Locust
starts one user per second and a short run never reaches its users.

Where Windows Smart App Control blocks Locust's gevent DLL ("An Application Control policy
has blocked this file"), Locust can't run natively. `bench_stack.py locust` runs it in a
container instead (image `notifyx-locust:bench`, built once from `notifyx-app:dev` and
`requirements/development.txt`), inside the api container's network, so the host is still
`localhost`.

Without `--headless` Locust serves its web UI on http://localhost:8089.

| `--scenario` | Load | Ends when |
|---|---|---|
| `0` baseline | 100 OTP requests | all were sent |
| `a` isolation | 10,000 bulk + 100 OTP requests, the OTPs spread evenly through the bulk | all were sent |
| `b` control | the same as `a`, against a single shared worker pool | all were sent |
| `c` API latency | bulk and OTP requests, 100:1 | the ramp and `--hold-seconds` are over |
| `d` fault run | 3,000 bulk + 30 OTP requests while one fault is injected (below) | all were sent |

| `--tier` | Users | | `--tier` | Users |
|---|---|---|---|---|
| `1` | 0 to 500 | | `5` | 3,000 to 5,000 |
| `2` | 500 to 1,000 | | `6` | 5,000 to 7,500 |
| `3` | 1,000 to 2,000 | | `7` | 7,500 to 10,000 |
| `4` | 2,000 to 3,000 | | `0` | plain `-u` / `-r`, no ramp |

Users climb from the tier's first number to its second over `--ramp-seconds` (default 60)
and stay there. Each user sends one request per second, so users are also the requests per
second the API is asked for. `--bulk-total` and `--otp-total` change a scenario's budget for a
small trial run.

### Scenario B: the single shared pool

`worker-shared` (compose profile `shared-pool`) is one pool of 12 processes for the `otp`,
`bulk` and `maintenance` queues: as many processes as `worker-otp` (4) and `worker-bulk` (8)
together. Run scenario `a` on the dedicated pools and scenario `b` on this one, with the same
variables and the same load, and compare the OTP queue wait.

```powershell
docker compose stop worker-otp worker-bulk          # or they take the tasks
docker compose up -d worker-shared
locust -f load_tests/locustfile.py --scenario b --tier 0 -u 50 -r 50 --headless
python load_tests/measure.py --run <run id> --json

docker compose --profile shared-pool rm -sf worker-shared    # back to the dedicated pools
docker compose up -d worker-otp worker-bulk
```

`WORKER_SHARED_CONCURRENCY` (12) and `WORKER_SHARED_PREFETCH` (4, the bulk pool's value)
change the pool.

A and B only show something when a bulk backlog exists while the OTPs arrive: the API must
accept bulk emails faster than the workers send them. `measure.py` prints that backlog
("Bulk backlog when an OTP was queued"). On `runserver` (about 20 to 30 requests per second)
that needs `FAKE_PROVIDER_LATENCY_MS=500`; at 100 ms the eight bulk processes keep up and no
backlog forms.

Run the API with `DB_CONN_MAX_AGE=0` when several runs follow each other on `runserver`:
otherwise the threads of the earlier run keep their database connections for ten minutes and
the next run fails with "too many clients already".

Before any load, `locustfile.py` sends one probe email and stops unless a worker handled it
with the fake provider, so a run can't reach a real provider by mistake. It also refuses any
host that is not local.

Limits found on 2026-12-13 (a laptop, `runserver`):

- **`runserver` can't serve the tiers.** It starts a thread and a database connection per
  request. At 500 users PostgreSQL ran out of connections (`max_connections` 100, "too many
  clients already") and 67% of the requests failed; around 30 to 40 requests per second the
  API's median latency was already above 1 s. Tiers 1 to 7 and scenario C need the API on
  gunicorn in Docker (the `api` service, above; not yet run under load). Scenarios 0, A and B measure the workers and run on
  `runserver` with `--tier 0` and a few dozen users.
- One Locust process, not `--master` / `--worker`: the request budget is counted in memory.
- Stop Memurai (a Windows Redis service on 127.0.0.1:6379) first, or the API can reach a
  different Redis than the workers.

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
