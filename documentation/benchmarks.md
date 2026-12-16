# NotifyX: Benchmarks

| | |
|---|---|
| **Purpose** | The recorded load-test runs behind every performance number of NotifyX (rules.md golden rule 9) |
| **Run on** | 2026-12-14 (scenarios 0, A, B, C) and 2026-12-15 (scenario D) |
| **Status** | Scenarios 0, A, B, C and D recorded; A and B also with a bulk backlog (§4.6). |
| **How to repeat** | [load_tests/README.md](../load_tests/README.md), `load_tests/bench_stack.py` |
| **Related docs** | [phases.md](phases.md) task 6.3 · [prd.md](prd.md) §8 (NFR-P1 to P5) · [memory.md](memory.md) |

Read the limits in §2 before quoting a number. These runs used **60% of one laptop's CPU**, on
purpose. They show how the system behaves, not how fast it can go.

---

## 1. Summary

| Result | Value | Runs |
|---|---|---|
| Requests that failed without a fault | 0 of 151,751 | 0, A, B, C (30 runs) |
| Requests that failed in the fault runs | 2 of 27,270, both OTP requests while Redis was stopped (`503`) | D (9 runs) |
| Notifications not `SENT`, retried, dead-lettered or sent twice, without a fault | 0 | 0, A, B, C |
| Accepted notifications lost or sent twice under faults | 0 of 27,268 | D |
| Retried sends that then succeeded, 20% of the attempts failing | 1,806 of 1,807 (99.94%); 1 dead-lettered after six failed attempts | D |
| Highest API throughput reached | 48.7 requests/s (median), API p95 1100 ms | C, 50 users |
| API latency at 10 requests/s | p50 89 ms, p95 220 ms, p99 320 ms | C, 10 users |
| OTP queue wait with 10,000 bulk emails in the same run | p50 15 ms, p95 42 ms, p99 52 ms | A |
| OTP queue wait, OTPs only | p50 82 ms, p95 245 ms, p99 258 ms | 0 |
| Bulk emails sent per second | 46.6 (limited by what the API accepted) | A |
| OTP queue wait behind about 3,000 waiting bulk emails, dedicated pools | p50 19 ms, p95 131 ms, p99 419 ms | A at 500 ms |
| The same on one shared pool | p50 1666 ms, p95 1869 ms, p99 2002 ms | B at 500 ms |
| Dedicated pools against one shared pool, no backlog | no difference (§5) | A, B at 100 ms |

Against the targets of [prd.md §8](prd.md#8-non-functional-requirements):

| Target | Goal | Measured | Verdict |
|---|---|---|---|
| NFR-P1 | `POST /notifications/` p95 < 100 ms at 200 requests/s | p95 220 ms at 10 requests/s; ceiling 48.7 requests/s | **Missed** (§6.1) |
| NFR-P2 | OTP queue wait p95 < 1 s while 10,000 bulk emails are processing | p95 42 ms without a backlog, 131 ms behind about 3,000 waiting emails | **Met** (§5) |
| NFR-P3 | OTP end-to-end p95 < 3 s under the same load | p95 240 ms without a backlog, 1038 ms with one (500 ms of it is the provider) | **Met** |
| NFR-P4 | Bulk throughput ≥ 100 emails/s at 100 ms provider latency | 46.6 emails/s | **Missed** (§6.2) |
| NFR-P5 | Outbox relay lag p95 < 2 s when the fast path fails | not measured directly; everything was published at most 32.8 s after it was accepted, with Redis down for about 31 s | **Open** (§4.7) |

## 2. Limits of these numbers

- **CPU cap.** The containers of the run had hard Docker CPU limits adding up to 60% of the
  logical cores (7.2 of 12). The API had 3.02 CPUs. Without the cap, single trial runs on the
  same laptop reached 94 requests/s (memory.md, 2026-12-14); those are not recorded here.
- **One laptop.** The load generator, the API, the workers, PostgreSQL and Redis shared one
  6-core machine. The cap holds the containers, not the machine: the host's total CPU read
  between 11% and 100% at the sample, because Windows, Docker's virtual machine and other
  programs come on top.
- **Development settings.** `config.settings.development` with `DEBUG` on and INFO logs to the
  console. Logging alone cost about a fifth of the throughput in a trial.
- **Fake provider.** No email left the machine. Each send waits 100 ms and succeeds.
- **The benchmark database was not empty.** It held about 50,000 notifications from earlier
  trials at the start and about 240,000 after the last run.
- **Small OTP samples in scenario C.** One request in 101 is an OTP, so a C run has 7 to 33
  OTPs. Its OTP percentiles are rough.
- **One CPU and memory sample per run** (`docker stats`), not a series.
- **The laptop was on battery** (Balanced power plan) when this was checked at 17:40, and it
  went into standby whenever no one used it. One counted run was hit (`fc40-1`, §4.4).

## 3. Setup

### 3.1 Hardware and system

| Item | Value |
|---|---|
| Machine | Laptop, AMD Ryzen 5 7535U, 6 cores / 12 logical, 15.2 GB RAM |
| System | Windows 11 Pro, Smart App Control on |
| Docker | Docker Desktop, engine 29.8.0, virtual machine with 12 CPUs and 7.4 GiB |

### 3.2 Software

| Part | Version and settings |
|---|---|
| Image | `notifyx-app:dev`, Python 3.14.11, Django 6.0.1, DRF 3.18.3, Celery 5.7.0 |
| API | gunicorn 27.0.1, gthread, 3 processes x 2 threads, keep-alive off |
| `worker-otp` | queue `otp`, 4 processes, prefetch 1 |
| `worker-bulk` | queues `bulk,maintenance`, 8 processes, prefetch multiplier 4 |
| `worker-shared` (scenario B only) | queues `otp,bulk,maintenance`, 12 processes, prefetch multiplier 4 |
| PostgreSQL | 17.12 in the compose network (`docker-compose.bench.yml`), default settings |
| Redis | 7.4.12, append-only file, `noeviction` |
| Provider | `fake`, `FAKE_PROVIDER_LATENCY_MS=100`, no injected faults |
| Rate limits | `THROTTLE_RATE_NOTIFICATIONS` and `THROTTLE_RATE_OTP_SEND` at 6000000/min |
| Load generator | Locust 2.48.0, one process, in a container inside the api container's network |

### 3.3 CPU limits (60% of 12 logical cores = 7.2 CPUs)

| Container | CPUs |
|---|---|
| api | 3.02 |
| worker-bulk | 1.8 |
| worker-otp | 0.58 |
| worker-shared (scenario B, instead of the two above) | 2.38 |
| postgres | 1.08 |
| Locust | 0.58 |
| Redis, outbox-relay, beat | no limit; a few percent of one core |

### 3.4 Commands

```powershell
python load_tests/bench_stack.py up                    # scenarios 0, A, C
$env:POSTGRES_HOST="127.0.0.1"; $env:POSTGRES_PORT="5433"
python load_tests/setup_load_test.py                   # once

python load_tests/bench_stack.py locust -- --scenario 0 --tier 0 -u 10 -r 10 --run-id <id> --only-summary
python load_tests/bench_stack.py locust -- --scenario a --tier 0 -u 50 -r 50 --run-id <id> --only-summary
python load_tests/bench_stack.py locust -- --scenario c --tier 0 -u <users> -r <users> --ramp-seconds 10 --hold-seconds 60 --run-id <id> --only-summary

python load_tests/bench_stack.py up --shared-pool      # scenario B
python load_tests/bench_stack.py locust -- --scenario b --tier 0 -u 50 -r 50 --run-id <id> --only-summary

python load_tests/measure.py --run <id> --json         # after every run
python load_tests/bench_stack.py down
```

Each Locust user sends one request per second, so users are the requests per second asked
for. Every run was followed by `measure.py`, which waits until every notification of the run
has a final status; the next run started on empty queues.

### 3.5 What the columns mean

| Column | Source | Meaning |
|---|---|---|
| Requests, failed, requests/s, API p50 / p95 / p99 | Locust | All requests of the run (`POST /notifications/` and `POST /otp/send/`), time until the `202` |
| Queue wait | `measure.py` | `processing_started_at − queued_at` per notification |
| Delivery | `measure.py` | From the notification's creation until the provider accepted it |
| Sent/s | `measure.py` | `SENT` count over the run window |
| Backlog | `measure.py` | Bulk emails waiting at the moment an OTP was queued (median over the run's OTPs) |

Every table gives the three runs and their median.

## 4. Results

### 4.1 Scenario 0, baseline: 100 OTP requests, no bulk traffic

10 users, about 10 seconds.

| Run | Requests | Failed | Requests/s | API p50 | p95 | p99 | OTP queue wait p50 | p95 | p99 | OTP delivery p50 | p95 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| `f0-4` | 100 | 0 | 9.51 | 140 ms | 1400 ms | 1474 ms | 82 ms | 245 ms | 258 ms | 265 ms | 393 ms |
| `f0-5` | 100 | 0 | 9.83 | 78 ms | 250 ms | 300 ms | 111 ms | 1456 ms | 1542 ms | 247 ms | 1665 ms |
| `f0-6` | 100 | 0 | 9.82 | 76 ms | 190 ms | 330 ms | 71 ms | 185 ms | 203 ms | 191 ms | 304 ms |
| **Median** | 100 | 0 | 9.82 | 78 ms | 250 ms | 330 ms | 82 ms | 245 ms | 258 ms | 247 ms | 393 ms |

All 300 OTPs `SENT`, none retried.

Two more runs were made and are **not counted**: `f0-1` and `f0-2` ran while the host was at
96 to 100% CPU from the assistant's own diagnostic commands (OTP queue wait p95 713 ms and
2699 ms). `f0-3` was stopped half way.

### 4.2 Scenario A, isolation: 10,000 bulk + 100 OTP, dedicated pools

50 users, about 215 seconds, the OTPs spread evenly through the bulk.

| Run | Requests | Failed | Requests/s | API p50 | p95 | p99 | OTP queue wait p50 | p95 | p99 | OTP delivery p50 | p95 | Bulk queue wait p50 | p95 | Bulk sent/s | Backlog |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `fa-1` | 10,100 | 0 | 46.62 | 85 ms | 1400 ms | 2600 ms | 15 ms | 61 ms | 78 ms | 159 ms | 240 ms | 43 ms | 1333 ms | 46.15 | 9 |
| `fa-2` | 10,100 | 0 | 47.06 | 140 ms | 1400 ms | 2300 ms | 17 ms | 42 ms | 52 ms | 174 ms | 277 ms | 350 ms | 1477 ms | 46.59 | 27 |
| `fa-3` | 10,100 | 0 | 49.84 | 230 ms | 660 ms | 830 ms | 13 ms | 25 ms | 47 ms | 150 ms | 192 ms | 110 ms | 224 ms | 49.30 | 17 |
| **Median** | 10,100 | 0 | 47.06 | 140 ms | 1400 ms | 2300 ms | 15 ms | 42 ms | 52 ms | 159 ms | 240 ms | 110 ms | 1333 ms | 46.59 | 17 |

All 30,300 notifications `SENT`; 0 retried, 0 dead letters, 0 sent twice.

### 4.3 Scenario B, control: the same load, one shared pool

The same 50 users and budget as A. `worker-shared` replaces both dedicated pools: 12
processes (as many as 4 + 8) and 2.38 CPUs (as much as 0.58 + 1.8).

| Run | Requests | Failed | Requests/s | API p50 | p95 | p99 | OTP queue wait p50 | p95 | p99 | OTP delivery p50 | p95 | Bulk queue wait p50 | p95 | Bulk sent/s | Backlog |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `fb-1` | 10,100 | 0 | 44.11 | 320 ms | 2000 ms | 2700 ms | 24 ms | 66 ms | 127 ms | 198 ms | 333 ms | 23 ms | 75 ms | 43.77 | 9 |
| `fb-2` | 10,100 | 0 | 47.92 | 87 ms | 1100 ms | 2300 ms | 14 ms | 40 ms | 61 ms | 153 ms | 242 ms | 15 ms | 53 ms | 47.44 | 9 |
| `fb-3` | 10,100 | 0 | 49.56 | 64 ms | 720 ms | 1200 ms | 13 ms | 37 ms | 50 ms | 152 ms | 227 ms | 12 ms | 40 ms | 49.06 | 8 |
| **Median** | 10,100 | 0 | 47.92 | 87 ms | 1100 ms | 2300 ms | 14 ms | 40 ms | 61 ms | 153 ms | 242 ms | 15 ms | 53 ms | 47.44 | 9 |

All 30,300 notifications `SENT`; 0 retried, 0 dead letters, 0 sent twice.

### 4.4 Scenario C: API latency at increasing request rates

Dedicated pools. 100 bulk requests for every OTP request. 10 seconds of ramp, 60 seconds on
top. Medians of three runs:

| Users | Requests/s | API p50 | API p95 | API p99 | OTP queue wait p95 | Bulk queue wait p50 | p95 | Bulk sent/s |
|---|---|---|---|---|---|---|---|---|
| 10 | 9.94 | 89 ms | 220 ms | 320 ms | 17 ms | 11 ms | 47 ms | 9.88 |
| 20 | 19.83 | 220 ms | 720 ms | 990 ms | 78 ms | 20 ms | 71 ms | 19.67 |
| 30 | 29.30 | 300 ms | 900 ms | 1700 ms | 42 ms | 33 ms | 103 ms | 29.02 |
| 40 | 38.95 | 320 ms | 930 ms | 1700 ms | 40 ms | 52 ms | 166 ms | 38.62 |
| 50 | 48.69 | 180 ms | 1100 ms | 1600 ms | 42 ms | 170 ms | 581 ms | 47.78 |

The runs:

| Run | Requests | Failed | Requests/s | API p50 | p95 | p99 | OTPs | OTP queue wait p50 | p95 | Bulk queue wait p50 | p95 | Bulk sent/s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `fc10-1` | 704 | 0 | 9.90 | 74 ms | 160 ms | 200 ms | 7 | 11 ms | 20 ms | 10 ms | 53 ms | 9.85 |
| `fc10-2` | 707 | 0 | 9.94 | 100 ms | 270 ms | 510 ms | 7 | 13 ms | 17 ms | 13 ms | 40 ms | 9.88 |
| `fc10-3` | 710 | 0 | 9.98 | 89 ms | 220 ms | 320 ms | 7 | 10 ms | 13 ms | 11 ms | 47 ms | 9.88 |
| `fc20-1` | 1,399 | 0 | 19.90 | 270 ms | 680 ms | 890 ms | 13 | 18 ms | 44 ms | 18 ms | 66 ms | 19.70 |
| `fc20-2` | 1,396 | 0 | 19.83 | 220 ms | 720 ms | 990 ms | 13 | 18 ms | 78 ms | 20 ms | 71 ms | 19.67 |
| `fc20-3` | 1,394 | 0 | 19.69 | 220 ms | 760 ms | 1100 ms | 13 | 24 ms | 82 ms | 25 ms | 77 ms | 19.60 |
| `fc30-1` | 1,846 | 0 | 26.03 | 300 ms | 2100 ms | 3600 ms | 18 | 21 ms | 369 ms | 49 ms | 127 ms | 25.93 |
| `fc30-2` | 2,069 | 0 | 29.37 | 300 ms | 900 ms | 1500 ms | 20 | 18 ms | 42 ms | 33 ms | 103 ms | 29.13 |
| `fc30-3` | 2,052 | 0 | 29.30 | 50 ms | 610 ms | 1700 ms | 20 | 11 ms | 41 ms | 12 ms | 63 ms | 29.02 |
| `fc40-1` | 2,225 | 0 | 9.39 | 320 ms | 2900 ms | 5700 ms | 22 | 19 ms | 87 ms | 52 ms | 175 ms | 9.32 |
| `fc40-2` | 2,737 | 0 | 38.95 | 200 ms | 930 ms | 1700 ms | 27 | 16 ms | 40 ms | 40 ms | 166 ms | 38.62 |
| `fc40-3` | 2,777 | 0 | 39.50 | 340 ms | 850 ms | 1000 ms | 27 | 16 ms | 36 ms | 54 ms | 149 ms | 39.07 |
| `fc50-1` | 3,381 | 0 | 48.08 | 210 ms | 1200 ms | 1700 ms | 33 | 15 ms | 32 ms | 176 ms | 581 ms | 47.56 |
| `fc50-2` | 3,432 | 0 | 48.80 | 180 ms | 1000 ms | 1600 ms | 33 | 18 ms | 42 ms | 147 ms | 579 ms | 48.18 |
| `fc50-3` | 3,422 | 0 | 48.69 | 180 ms | 1100 ms | 1600 ms | 33 | 16 ms | 74 ms | 170 ms | 1043 ms | 47.78 |

All notifications of the 15 runs `SENT`; 0 retried, 0 dead letters, 0 sent twice.

`fc40-1` is an outlier with a known cause: Windows put the laptop into Modern Standby from
16:37:30 to 16:40:16 (System event log, Kernel-Power 506 and 507), in the middle of the run
(16:36:47 to 16:41:03). The run took four minutes instead of one and a half; hence 9.39
requests/s as Locust printed it and p99 5700 ms. No other counted run overlaps a standby
period. `fc30-1` also has a long tail (p99 3600 ms, host at 88% at its sample) without a
known cause. Both stay in the tables; the medians are not affected.

### 4.5 CPU and memory

One `docker stats` sample per run, during the load. Ranges over the runs of a scenario; CPU
in percent of one core.

| Scenario | api | worker-bulk | worker-otp | postgres | redis | Locust | Host total |
|---|---|---|---|---|---|---|---|
| 0 | 19 to 40% | below 1% | 16 to 31% | 8 to 25% | 3 to 10% | 2 to 5% | 21 to 73% |
| A | 140 to 277% | 124 to 184% | 1 to 3% | 72 to 96% | 10 to 17% | 15 to 28% | 57 to 100% |
| B | 115 to 257% | 93 to 185% (worker-shared) | | 62 to 94% | 9 to 13% | 16 to 26% | 34 to 88% |
| C, 10 users | 16 to 30% | 14 to 23% | below 1% | 7 to 20% | 2 to 6% | 2 to 4% | 11 to 43% |
| C, 50 users | 203 to 275% | 159 to 189% | 2 to 5% | 80 to 111% | 13 to 27% | 27 to 34% | 87 to 100% |

| Container | Memory during the runs |
|---|---|
| api | 247 to 280 MiB |
| worker-bulk | 500 to 608 MiB |
| worker-otp | 278 to 316 MiB |
| worker-shared | 845 to 874 MiB |
| postgres | 24 to 235 MiB (it grew with the data) |
| redis | 21 to 30 MiB |
| Locust | 50 to 52 MiB |

### 4.6 Scenarios A and B with a bulk backlog (provider latency 500 ms)

The same load and limits as 4.2 and 4.3; only `FAKE_PROVIDER_LATENCY_MS` is 500 instead of
100 (`bench_stack.py up --latency-ms 500`, and `--shared-pool` for B). Now the API accepts
bulk emails about three times faster than the workers send them, so thousands wait while
the OTPs arrive.

**A, dedicated pools:**

| Run | Requests | Failed | Requests/s | API p50 | p95 | p99 | OTP queue wait p50 | p95 | p99 | max | OTP delivery p50 | p95 | Bulk sent/s | Backlog |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `fa500-3` | 10,100 | 0 | 49.60 | 180 ms | 670 ms | 1100 ms | 12 ms | 29 ms | 58 ms | 259 ms | 549 ms | 596 ms | 14.80 | 3,512 |
| `fa500-4` | 10,100 | 0 | 38.09 | 210 ms | 3000 ms | 6900 ms | 19 ms | 131 ms | 419 ms | 2380 ms | 580 ms | 1038 ms | 14.36 | 3,181 |
| `fa500-5` | 10,100 | 0 | 25.16 | 860 ms | 5600 ms | 11000 ms | 36 ms | 577 ms | 1794 ms | 2321 ms | 668 ms | 1674 ms | 12.80 | 3,047 |
| **Median** | 10,100 | 0 | 38.09 | 210 ms | 3000 ms | 6900 ms | 19 ms | 131 ms | 419 ms | 2321 ms | 580 ms | 1038 ms | 14.36 | 3,181 |

**B, one shared pool:**

| Run | Requests | Failed | Requests/s | API p50 | p95 | p99 | OTP queue wait p50 | p95 | p99 | max | OTP delivery p50 | p95 | Bulk sent/s | Backlog |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `fb500-1` | 10,100 | 0 | 49.84 | 230 ms | 650 ms | 840 ms | 1666 ms | 1837 ms | 1891 ms | 1908 ms | 2207 ms | 2383 ms | 21.94 | 2,823 |
| `fb500-2` | 10,100 | 0 | 49.00 | 130 ms | 880 ms | 1600 ms | 1650 ms | 1869 ms | 2002 ms | 2034 ms | 2189 ms | 2473 ms | 21.75 | 2,756 |
| `fb500-3` | 10,100 | 0 | 34.06 | 370 ms | 3900 ms | 7400 ms | 1787 ms | 2160 ms | 3158 ms | 3286 ms | 2372 ms | 2916 ms | 20.06 | 1,796 |
| **Median** | 10,100 | 0 | 49.00 | 230 ms | 880 ms | 1600 ms | 1666 ms | 1869 ms | 2002 ms | 2034 ms | 2207 ms | 2473 ms | 21.75 | 2,756 |

All 60,600 notifications `SENT`; 0 retried, 0 dead letters, 0 sent twice. Backlog is the
median number of bulk emails waiting when an OTP was queued; it peaked between 4,551 and
6,939.

How clean these runs are:

- **Not counted:** `fa500-1` and `fa500-2`. The laptop went into Modern Standby during them
  (17:12:16 to 17:28:20 and 17:32:02 to 17:34:42, System event log). For the record, their
  OTP queue wait p95 was 42 ms and 18 ms.
- **Counted but disturbed:** `fa500-4`, `fa500-5` and `fb500-3` ran while other programs kept
  the host at 96 to 100% (no standby). They accepted fewer requests per second and have long
  API tails. `fa500-3`, `fb500-1` and `fb500-2` ran undisturbed.
- After 17:35 the computer was kept awake and on its charger; the runs before that were on
  battery.

CPU at the sample (percent of one core): A: api 158 to 283%, worker-bulk 57 to 88%,
worker-otp 1 to 5%, postgres 70 to 96%. B: api 204 to 283%, worker-shared 79 to 147%,
postgres 36 to 119%.

### 4.7 Scenario D: fault runs

Recorded on 2026-12-15, on battery, no standby. The same 60% CPU cap and the dedicated
pools; provider latency 100 ms. Each run sends 3,000 bulk + 30 OTP requests with 40 users
(about 75 seconds) while one fault happens. Retry waits were shortened so a run ends in
minutes: `RETRY_BACKOFF_MAX_SECONDS=30` (default 600), and for the Redis and worker runs
`STALE_QUEUED_SECONDS=60` (default 900). Retries stay at their defaults: 5 for an email, 3
for an OTP.

```powershell
python load_tests/bench_stack.py up --transient-rate 0.2 --retry-backoff-max 30
python load_tests/bench_stack.py locust -- --scenario d --tier 0 -u 40 -r 40 --run-id <id> --only-summary

python load_tests/bench_stack.py up --retry-backoff-max 30 --stale-queued 60
python load_tests/bench_stack.py locust --fault redis --fault-after 20 --fault-for 30 -- --scenario d --tier 0 -u 40 -r 40 --run-id <id> --only-summary
python load_tests/bench_stack.py locust --fault worker --fault-after 20 --fault-for 10 -- --scenario d --tier 0 -u 40 -r 40 --run-id <id> --only-summary
```

**What happened to the notifications:**

| Run | Fault | Requests | Failed | Accepted | `SENT` | Retried | Of them sent | Dead letters | Sent twice | Unpublished |
|---|---|---|---|---|---|---|---|---|---|---|
| `fd-transient-1` | 20% of the attempts fail | 3,030 | 0 | 3,030 | 3,030 | 602 | 602 | 0 | 0 | 0 |
| `fd-transient-2` | the same | 3,030 | 0 | 3,030 | 3,029 | 585 | 584 | 1 | 0 | 0 |
| `fd-transient-3` | the same | 3,030 | 0 | 3,030 | 3,030 | 620 | 620 | 0 | 0 | 0 |
| `fd-redis-1` | Redis stopped for 31 s | 3,030 | 1 | 3,029 | 3,029 | 6 | 6 | 0 | 0 | 0 |
| `fd-redis-2` | the same | 3,030 | 1 | 3,029 | 3,029 | 0 | 0 | 0 | 0 | 0 |
| `fd-redis-3` | the same (32 s) | 3,030 | 0 | 3,030 | 3,030 | 0 | 0 | 0 | 0 | 0 |
| `fd-worker-1` | bulk worker killed, back after 11 s | 3,030 | 0 | 3,030 | 3,030 | 4 | 4 | 0 | 0 | 0 |
| `fd-worker-2` | the same | 3,030 | 0 | 3,030 | 3,030 | 0 | 0 | 0 | 0 | 0 |
| `fd-worker-3` | the same (10 s) | 3,030 | 0 | 3,030 | 3,030 | 0 | 0 | 0 | 0 | 0 |
| **Total** | | 27,270 | 2 | 27,268 | 27,267 | 1,817 | 1,816 | 1 | 0 | 0 |

**Latency under each fault** (three runs, then the median):

| Fault | Requests/s | API p50 | API p95 | API p99 | OTP queue wait p95 | Bulk queue wait p95 | Bulk delivery p95 | Slowest bulk delivery |
|---|---|---|---|---|---|---|---|---|
| 20% fail | 37.1, 39.6, 39.7 | 160, 280, 190 ms | 1400, 600, 720 ms | 2700, 750, 1000 ms | 1015, 768, 459 ms | 22.2, 21.4, 23.0 s | 26.9, 26.5, 26.7 s | 86.4, 78.4, 81.9 s |
| **Median** | 39.6 | 190 ms | 720 ms | 1000 ms | 768 ms | 22.2 s | 26.7 s | 81.9 s |
| Redis stopped | 27.7, 28.1, 27.5 | 49, 44, 29 ms | 570, 560, 560 ms | 31, 29, 33 s | 35, 1321, 7579 ms | 4.7, 12.2, 10.1 s | 5.0, 12.5, 10.2 s | 40.8, 45.3, 45.2 s |
| **Median** | 27.7 | 44 ms | 560 ms | 31 s | 1321 ms | 10.1 s | 10.2 s | 45.2 s |
| Worker killed | 39.6, 39.7, 39.6 | 250, 240, 280 ms | 550, 530, 550 ms | 740, 720, 660 ms | 18, 36, 19 ms | 17.1, 14.1, 14.5 s | 17.2, 14.2, 14.6 s | 107.4, 77.8, 15.9 s |
| **Median** | 39.6 | 250 ms | 550 ms | 720 ms | 19 ms | 14.5 s | 14.6 s | 77.8 s |

What each fault shows:

- **20% of the send attempts fail.** 1,807 notifications needed more than one attempt (1,786
  emails, 21 OTPs) and 1,806 of them were sent: a retry success rate of 99.94%. One email
  failed six times in a row, ended `FAILED` and is in the dead-letter store
  (`RETRIES_EXHAUSTED`); with a 20% failure rate that is expected about once in 15,000
  emails. Nothing was sent twice. An OTP that needs a retry waits for it, so the OTP queue
  wait p95 rose to 768 ms.
- **Redis stopped for about 31 s** (20 seconds into the run). Nothing that was accepted was
  lost: 9,088 of 9,088 `SENT`, 0 events left unpublished, 0 duplicates. Two OTP requests were
  refused with `503` (an OTP can't be created without its store). The API did not fail fast:
  requests waited, the slowest 35 to 37 s, and its CPU was near 0% during the outage. The
  wait is name resolution, not Redis's timeouts (reproduced 2026-12-15 in a separate
  container): Docker removes a stopped container's name, a lookup of it then takes about 4 s,
  and one request makes several (rate limit, OTP store, broker). A Redis that refuses
  connections or does not answer would be bounded by the 2 s socket timeouts; that case was
  not run. **Changed after these runs** (2026-12-15, `REDIS_DOWN_PAUSE_SECONDS`, 5 s): after
  one failed connection a process leaves Redis alone for the pause, and a background thread,
  not a request, checks once per pause whether it is back. In a trial with one process and
  one request every 0.5 s through a 36 s outage (2026-12-16), the request that found Redis
  down took 11.75 s and the other 46 took 0.01 to 0.04 s (emails `202`, OTPs `503`); a second
  after Redis was started again every request was normal. The scenario D runs above were
  made before this change and were not repeated. 54, 30
  and 15 emails were accepted while Redis was down and published later, at most 32.8 s after
  they were accepted.
- **The bulk worker killed** (SIGKILL, back after 10 to 11 s). Every email was sent and none
  twice. OTPs were not affected (queue wait p95 18 to 36 ms): they have their own pool. Bulk
  emails waited 14 to 17 s at p95. In two runs a few emails that died with the worker came
  back only through the recovery task, after 78 and 107 s.

**NFR-P5** (outbox relay lag p95 < 2 s when the fast path fails) is not answered by these
runs. `measure.py` gives the time from accepted to published, which includes the outage
itself; the time from "Redis is back" to "published" was not measured. The largest value,
32.8 s against an outage of about 31 s plus Redis's start, is consistent with a lag of a
second or two, but that is a reading, not a measurement.

CPU and memory were sampled 45 s into each run. In the Redis runs that fell inside the
outage: every container was near 0%. Otherwise api 67 to 167%, worker-bulk 86 to 164%,
postgres 40 to 89%. Memory as in §4.5, except worker-bulk up to 789 MiB in the retry runs
and postgres up to 551 MiB (the database had grown to about 240,000 notifications).

## 5. Queue isolation: what A and B show

**With a backlog, the dedicated OTP pool is the difference between milliseconds and
seconds.** Behind about 3,000 waiting bulk emails (§4.6):

| | Dedicated pools (A) | One shared pool (B) |
|---|---|---|
| OTP queue wait, median of three runs | p50 19 ms, p95 131 ms | p50 1666 ms, p95 1869 ms |
| Best run | p95 29 ms | p95 1837 ms |
| Worst run | p95 577 ms | p95 2160 ms |
| OTP delivery (accepted to sent) | p50 580 ms, p95 1038 ms | p50 2207 ms, p95 2473 ms |

The worst dedicated run, on a disturbed machine, is still three times faster than the best
shared run. On the shared pool an OTP waits about 1.7 s at the median. The likely
reason (it fits the numbers, it was not traced): the pool takes up to 48 bulk emails in
advance (12 processes, prefetch 4), about two seconds of work at 500 ms each, and an OTP
that arrives waits behind those. The dedicated pool has four processes that never touch a
bulk email.

The price: the shared pool sends bulk emails faster (21.8 a second against 14.4), because
all 12 processes work on them while the four OTP processes of A stand almost idle.

**Without a backlog there is nothing to isolate.** At 100 ms provider latency (§4.2, §4.3)
the workers sent as fast as the API accepted, only 9 to 27 bulk emails were waiting when an
OTP arrived, and the OTP queue wait p95 was 42 ms on dedicated pools and 40 ms on the shared
pool.

The baseline (scenario 0) is slower than A at 100 ms although it has no bulk traffic. It
sends 10 OTPs a second to an OTP pool limited to 0.58 CPUs; A sends about 0.5 a second. One
of its runs (`f0-5`) had a p95 of 1456 ms on a quiet host; that tail is not explained.

## 6. Missed targets

### 6.1 NFR-P1: API p95 < 100 ms at 200 requests/s

Measured: p95 220 ms at 10 requests/s, and a ceiling near 49 requests/s.

- **The API is CPU-bound.** One request costs about 25 ms of CPU alone and 40 to 48 ms under
  load (profiled 2026-12-14). With 3.02 CPUs that is the 49 requests/s measured. Without the
  cap, 8 processes reached 94 requests/s in a trial; 200 would need about 8 to 10 free cores
  for the API alone.
- **One request makes 14 SQL statements** (authentication, template, two inserts, then the
  outbox fast path with six more) and one Redis publish, all inside the request.
- **INFO logging to the console** is part of that CPU: a trial without it gave 103 instead of
  80 requests/s on the same processes.
- **Locust's users send together.** They start in the same second and then all send once a
  second, so even 10 users arrive as bursts of 10. That lifts p95 at low rates.

What would move it, none done yet: fewer statements in the fast path; JSON or WARNING logs
and `DEBUG` off; more API processes on more cores; a load generator on another machine.

### 6.2 NFR-P4: bulk throughput ≥ 100 emails/s

Measured: 46.6 emails/s in A.

- **The workers were not the limit here.** They sent as fast as the API accepted (47/s) and
  the backlog stayed near zero, so this number is the API's ceiling, not the workers'.
- The workers' own ceiling under the cap was not measured in these runs. Without a cap, 8
  bulk processes sent 52 to 54 emails/s in trials: each send takes about 150 ms in all, 100 ms
  of it the simulated provider. 100 emails/s needs about 16 bulk processes at that cost.

## 7. Not measured yet

- **NFR-P5**, the outbox relay's lag after a broker outage ends (§4.7).
- **Scenario D's Redis runs with the pause** that was added after them (§4.7): only a
  single-process trial exists. The one request per process that finds Redis down still waits
  about 12 s.
- The tiers of 500 to 10,000 users. The capped stack stops near 50 requests/s.
- Runs without the CPU cap, and runs with production settings.

## 8. Raw data

Per run: Locust's summary and `measure.py`'s JSON (`load_tests/results/<run>.json`,
git-ignored, on the machine that ran them). Run ids: `f0-4`, `f0-5`, `f0-6`; `fa-1` to `fa-3`;
`fb-1` to `fb-3`; `fc10-1` to `fc50-3`; `fa500-3` to `fa500-5`; `fb500-1` to `fb500-3`; `fd-transient-1` to `-3`, `fd-redis-1` to `-3`,
`fd-worker-1` to `-3`.
