"""Start and stop the benchmark stack on a share of this computer's CPU (phases.md task 6.3).

A load test must not take the whole machine. This script counts the logical cores, takes 60%
of them as the CPU budget (12 cores: 7.2) and divides it between the containers of the run
as hard Docker limits. The other 40% stays free for everything else.

    python load_tests/bench_stack.py plan        # only print the budget
    python load_tests/bench_stack.py up          # compose PostgreSQL, fake provider
    python load_tests/bench_stack.py up --shared-pool   # scenario B: one pool instead of two
    python load_tests/bench_stack.py locust -- --scenario c --tier 0 -u 100 -r 20
    python load_tests/bench_stack.py down        # back to the development stack

Scenario D, the fault runs (one fault per run):
    python load_tests/bench_stack.py up --transient-rate 0.2 --retry-backoff-max 30
    python load_tests/bench_stack.py locust -- --scenario d --tier 0 -u 40 -r 40
    python load_tests/bench_stack.py up --retry-backoff-max 30 --stale-queued 60
    python load_tests/bench_stack.py locust --fault redis --fault-for 30 -- --scenario d ...
    python load_tests/bench_stack.py locust --fault worker --fault-for 10 -- --scenario d ...
`--fault redis` stops Redis for --fault-for seconds, --fault-after (20) seconds into the
Locust run; `--fault worker` kills the bulk worker (SIGKILL) and starts it again.

`up` uses docker-compose.yml with docker-compose.bench.yml, applies the migrations, and starts
the api, both workers, the relay and beat with the fake provider and rate limits above any
load. `locust` runs Locust in a container inside the api container's network (Windows Smart
App Control blocks Locust's gevent DLL on some machines), with its own CPU limit.

The scripts that read the database from the host need the benchmark database's address:
    $env:POSTGRES_HOST="127.0.0.1"; $env:POSTGRES_PORT="5433"
    python load_tests/setup_load_test.py ; python load_tests/measure.py --run <run id>

Local stack only. It needs Docker and nothing else: no Django, and it never reads .env.
"""

import argparse
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE_FILES = ("docker-compose.yml", "docker-compose.bench.yml")
APP_SERVICES = ("api", "worker-otp", "worker-bulk", "outbox-relay", "beat")
DEDICATED_POOLS = ("worker-otp", "worker-bulk")
SHARED_POOL = "worker-shared"
LOCUST_IMAGE = "notifyx-locust:bench"
API_CONTAINER = "notifyx-api-1"
# Scenario D: the container each fault hits, and how it is taken down.
FAULTS = {
    "redis": ("notifyx-redis-1", "stop"),  # a clean stop: the broker and the OTP store are gone
    "worker": ("notifyx-worker-bulk-1", "kill"),  # SIGKILL: tasks die in the middle of a send
}

DEFAULT_SHARE = 0.6

# How the budget is divided. The API is CPU-bound and gets the most; the fake provider makes
# the workers wait more than they compute. The 2% left over is for Redis, the relay and beat,
# which have no limit and use a few percent of one core.
SPLIT = {
    "api": 0.42,
    "worker-bulk": 0.25,
    "worker-otp": 0.08,
    "postgres": 0.15,
    "locust": 0.08,
}


def plan(share: float) -> dict:
    """The CPU limits of one run. `share` is the part of the logical cores it may use."""
    cores = os.cpu_count() or 1
    budget = cores * share
    cpus = {name: max(0.25, round(budget * part, 2)) for name, part in SPLIT.items()}
    return {
        "cores": cores,
        "share": share,
        "budget": round(budget, 2),
        "cpus": cpus,
        # One gunicorn process per whole core of the API's limit: more processes than cores
        # only add context switches.
        "api_workers": max(2, int(cpus["api"])),
        "api_threads": 2,
    }


def environment(budget: dict, options: argparse.Namespace) -> dict:
    """The variables every `docker compose` command of the run gets (docker-compose.bench.yml)."""
    latency_ms = options.latency_ms
    env = dict(os.environ)
    # Scenario D. Left out unless asked for, so docker-compose.yml's defaults apply.
    for name, value in (
        ("FAKE_PROVIDER_TRANSIENT_RATE", options.transient_rate),
        ("RETRY_BACKOFF_MAX_SECONDS", options.retry_backoff_max),
        ("STALE_QUEUED_SECONDS", options.stale_queued),
    ):
        env.pop(name, None)
        if value is not None:
            env[name] = str(value)
    env.update(
        COMPOSE_FILE=os.pathsep.join(COMPOSE_FILES),
        WORKER_EMAIL_PROVIDER="fake",
        FAKE_PROVIDER_LATENCY_MS=str(latency_ms),
        THROTTLE_RATE_NOTIFICATIONS="6000000/min",
        THROTTLE_RATE_OTP_SEND="6000000/min",
        BENCH_API_WORKERS=str(budget["api_workers"]),
        BENCH_API_THREADS=str(budget["api_threads"]),
        BENCH_API_CPUS=str(budget["cpus"]["api"]),
        BENCH_WORKER_BULK_CPUS=str(budget["cpus"]["worker-bulk"]),
        BENCH_WORKER_OTP_CPUS=str(budget["cpus"]["worker-otp"]),
        BENCH_POSTGRES_CPUS=str(budget["cpus"]["postgres"]),
        # Scenario B's single pool gets what the two dedicated pools have together.
        BENCH_WORKER_SHARED_CPUS=str(
            round(budget["cpus"]["worker-bulk"] + budget["cpus"]["worker-otp"], 2)
        ),
    )
    return env


def development_environment() -> dict:
    """The shell's variables without anything a benchmark run sets."""
    drop = (
        "COMPOSE_FILE",
        "WORKER_EMAIL_PROVIDER",
        "FAKE_PROVIDER_",
        "THROTTLE_RATE_",
        "BENCH_",
        "RETRY_BACKOFF_MAX_SECONDS",
        "STALE_QUEUED_SECONDS",
    )
    return {name: value for name, value in os.environ.items() if not name.startswith(drop)}


def docker(*args: str, env: dict | None = None, check: bool = True) -> int:
    print("  $ docker " + " ".join(args), flush=True)
    return subprocess.run(["docker", *args], cwd=ROOT, env=env, check=check).returncode  # noqa: S603, S607


def show(budget: dict) -> None:
    print(
        f"{budget['cores']} logical cores, {budget['share']:.0%} for the load test: "
        f"{budget['budget']} CPUs. The rest stays free."
    )
    for name, cpus in budget["cpus"].items():
        extra = ""
        if name == "api":
            extra = f"   gunicorn {budget['api_workers']} x {budget['api_threads']} threads"
        print(f"  {name:<12} {cpus:>5} CPUs{extra}")


def up(budget: dict, options: argparse.Namespace) -> None:
    env = environment(budget, options)
    shared_pool = options.shared_pool
    docker("compose", "up", "-d", "postgres", env=env)
    docker("compose", "run", "--rm", "migrate", env=env)
    if shared_pool:
        # The dedicated pools would take the tasks: stop them first.
        docker("compose", "stop", *DEDICATED_POOLS, env=env)
        others = [name for name in APP_SERVICES if name not in DEDICATED_POOLS]
        docker("compose", "--profile", "shared-pool", "up", "-d", *others, SHARED_POOL, env=env)
    else:
        docker("compose", "--profile", "shared-pool", "rm", "-sf", SHARED_POOL, env=env)
        docker("compose", "up", "-d", *APP_SERVICES, env=env)
    print("Benchmark stack is up. Next: setup_load_test.py (top of this file), then locust.")


def down() -> None:
    env = development_environment()
    docker("compose", "--profile", "shared-pool", "rm", "-sf", SHARED_POOL, env=env)
    docker("compose", "up", "-d", *APP_SERVICES, env=env)
    bench = dict(env, COMPOSE_FILE=os.pathsep.join(COMPOSE_FILES))
    docker("compose", "stop", "postgres", env=bench)
    print("Development stack is back (host PostgreSQL, the .env provider, default rate limits).")


def inject_fault(fault: str, after: float, duration: float) -> None:
    """Scenario D: take one container down `after` seconds into the run, for `duration`."""
    container, how = FAULTS[fault]
    time.sleep(after)
    print(f"  FAULT {time.strftime('%H:%M:%S')}: docker {how} {container}", flush=True)
    subprocess.run(["docker", how, container], capture_output=True, check=False)  # noqa: S603, S607
    time.sleep(duration)
    print(f"  FAULT {time.strftime('%H:%M:%S')}: docker start {container}", flush=True)
    subprocess.run(["docker", "start", container], capture_output=True, check=True)  # noqa: S603, S607


def locust(budget: dict, arguments: list[str], options: argparse.Namespace) -> int:
    fault = None
    if options.fault:
        fault = threading.Thread(
            target=inject_fault, args=(options.fault, options.fault_after, options.fault_for)
        )
        fault.start()
    try:
        return run_locust(budget, arguments)
    finally:
        if fault:
            fault.join()  # never leave the container down


def run_locust(budget: dict, arguments: list[str]) -> int:
    if subprocess.run(["docker", "image", "inspect", LOCUST_IMAGE], capture_output=True).returncode:  # noqa: S603, S607
        dockerfile = (
            "FROM notifyx-app:dev\nUSER root\n"
            "RUN pip install --no-cache-dir -q -r requirements/development.txt\nUSER notifyx\n"
        )
        print(f"  building {LOCUST_IMAGE} (once)", flush=True)
        subprocess.run(  # noqa: S603
            ["docker", "build", "-q", "-t", LOCUST_IMAGE, "-"],  # noqa: S607
            input=dockerfile.encode(),
            check=True,
        )
    return docker(
        "run", "--rm",
        "--cpus", str(budget["cpus"]["locust"]),
        "--network", f"container:{API_CONTAINER}",
        "-v", f"{ROOT / 'load_tests'}:/lt:ro",
        LOCUST_IMAGE,
        "locust", "-f", "/lt/locustfile.py", "--host", "http://localhost:8000", "--headless",
        *arguments,
        check=False,
    )  # fmt: skip


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["plan", "up", "down", "locust"])
    parser.add_argument(
        "--share",
        type=float,
        default=DEFAULT_SHARE,
        help="part of the logical cores the load test may use (default 0.6)",
    )
    parser.add_argument("--latency-ms", type=int, default=100, help="fake provider latency")
    parser.add_argument(
        "--shared-pool",
        action="store_true",
        help="up: one worker pool for all queues (scenario B) instead of the two dedicated ones",
    )
    parser.add_argument(
        "--transient-rate", type=float, help="up: part of the send attempts that fail (scenario D)"
    )
    parser.add_argument(
        "--retry-backoff-max", type=int, help="up: longest wait before a retry, in seconds"
    )
    parser.add_argument(
        "--stale-queued", type=int, help="up: seconds until a lost task is published again"
    )
    parser.add_argument("--fault", choices=sorted(FAULTS), help="locust: fault during the run")
    parser.add_argument("--fault-after", type=float, default=20, help="seconds into the run")
    parser.add_argument("--fault-for", type=float, default=30, help="seconds the fault lasts")
    parser.add_argument("locust_arguments", nargs="*", help="after --: passed to locust")
    options = parser.parse_args()
    if not 0.1 <= options.share <= 1:
        parser.error("--share must be between 0.1 and 1")

    budget = plan(options.share)
    if options.action == "down":
        down()
        return 0
    show(budget)
    if options.action == "up":
        up(budget, options)
    elif options.action == "locust":
        return locust(budget, options.locust_arguments, options)
    return 0


if __name__ == "__main__":
    sys.exit(main())
