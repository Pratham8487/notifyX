"""Locust load scenarios for NotifyX (phases.md task 6.3).

Locust plays API clients: it sends HTTP requests to the API and records how long each took.
What happens after the 202 (queue wait, delivery, duplicates) is read from the database by
load_tests/measure.py, with the run id this file prints.

    python load_tests/setup_load_test.py                      # once: client, template, key
    locust -f load_tests/locustfile.py --scenario 0 --tier 1 --headless
    python load_tests/measure.py --run <run id>

Scenarios (--scenario):
    0   baseline: 100 OTP requests, no bulk traffic
    a   isolation: 10,000 bulk + 100 OTP requests, OTPs spread evenly through the bulk
    b   control: the same load as `a`; run it against the single shared worker pool
    c   API latency: bulk and OTP requests (100:1) for --hold-seconds after the ramp
    d   fault run: 3,000 bulk + 30 OTP requests while one fault is injected from outside
        (load_tests/bench_stack.py: failing sends, Redis stopped, the bulk worker killed)

Tiers (--tier): how many users send at once. Users ramp from the first number to the second
over --ramp-seconds, then stay there. Each user sends one request per second.
    1: 0-500      2: 500-1000     3: 1000-2000    4: 2000-3000
    5: 3000-5000  6: 5000-7500    7: 7500-10000   0: plain -u / -r, no ramp

Scenarios 0, a, b and d stop when every request of their budget was sent; c stops on time.

Rules: local stack only, workers on the fake provider (this file checks both before it
sends any load), and start the API with rate limits above the load, or it answers 429.
load_tests/README.md has the full commands.
"""

import itertools
import os
import time
import uuid
from pathlib import Path
from urllib.parse import urlparse

import requests
from locust import HttpUser, LoadTestShape, constant_throughput, events, task

KEY_FILE = Path(__file__).resolve().parent / ".api_key"
TEMPLATE_NAME = "load_test"
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

NOTIFICATIONS_URL = "/api/v1/notifications/"
OTP_SEND_URL = "/api/v1/otp/send/"

# (first users, last users) of each tier's ramp.
TIERS = {
    1: (0, 500),
    2: (500, 1000),
    3: (1000, 2000),
    4: (2000, 3000),
    5: (3000, 5000),
    6: (5000, 7500),
    7: (7500, 10000),
}

# Request budgets of each scenario. None: no budget, the run ends on time (scenario c).
SCENARIOS = {
    "0": {"bulk": 0, "otp": 100},
    "a": {"bulk": 10_000, "otp": 100},
    "b": {"bulk": 10_000, "otp": 100},
    "c": None,
    # Failed requests are expected while Redis is down: an OTP can't be created without its
    # store. Standard emails are still accepted (the outbox keeps them).
    "d": {"bulk": 3000, "otp": 30},
}
# Scenario c: one OTP request for this many bulk requests.
BULK_PER_OTP = 100


class Run:
    """What one test run still has to send. One process only: Locust's users are greenlets,
    so plain counters are safe. Not for distributed (--master / --worker) runs."""

    def __init__(self) -> None:
        self.run_id = ""
        self.headers: dict[str, str] = {}
        self.totals: dict[str, int] | None = {"bulk": 0, "otp": 0}
        self.left = {"bulk": 0, "otp": 0}
        self.in_flight = 0
        self.sequence = itertools.count()
        # Set once the checks at the start passed; until then no user sends anything.
        self.started_at: float | None = None
        self.aborted = False

    def start(self, run_id: str, api_key: str, totals: dict[str, int] | None) -> None:
        self.run_id = run_id
        self.headers = {"Authorization": f"Api-Key {api_key}"}
        self.totals = totals
        self.left = dict(totals) if totals else {"bulk": 0, "otp": 0}
        self.in_flight = 0
        self.sequence = itertools.count()
        self.started_at = None
        self.aborted = False

    def claim(self) -> tuple[str, int] | None:
        """The next request to send as (kind, number), or None when the budget is used up."""
        if self.started_at is None:
            return None  # the checks at the start are still running
        number = next(self.sequence)
        if self.totals is None:
            return ("otp" if number % (BULK_PER_OTP + 1) == BULK_PER_OTP else "bulk"), number
        kind = self._next_kind()
        if kind is None:
            return None
        self.left[kind] -= 1
        return kind, number

    def _next_kind(self) -> str | None:
        """Whichever kind is further behind its share, so OTPs are spread through the bulk."""
        bulk_left, otp_left = self.left["bulk"], self.left["otp"]
        if not bulk_left and not otp_left:
            return None
        if not bulk_left:
            return "otp"
        if not otp_left:
            return "bulk"
        otp_behind = otp_left * self.totals["bulk"] > bulk_left * self.totals["otp"]
        return "otp" if otp_behind else "bulk"

    @property
    def finished(self) -> bool:
        if self.totals is None or self.started_at is None:
            return False
        return not self.left["bulk"] and not self.left["otp"] and not self.in_flight


RUN = Run()


@events.init_command_line_parser.add_listener
def add_arguments(parser) -> None:
    group = parser.add_argument_group("NotifyX")
    group.add_argument("--scenario", choices=sorted(SCENARIOS), default="0", help="see above")
    group.add_argument(
        "--tier", type=int, choices=[0, *TIERS], default=1, help="user range, see above"
    )
    group.add_argument("--ramp-seconds", type=int, default=60, help="time to climb the tier")
    group.add_argument("--hold-seconds", type=int, default=120, help="scenario c: time on top")
    group.add_argument("--bulk-total", type=int, default=None, help="override the bulk budget")
    group.add_argument("--otp-total", type=int, default=None, help="override the OTP budget")
    group.add_argument("--run-id", default="", help="label of this run (default: random)")
    group.add_argument(
        "--skip-provider-check",
        action="store_true",
        help="don't check that the workers use the fake provider (Mailpit runs only)",
    )


@events.test_start.add_listener
def start_run(environment, **_kwargs) -> None:
    options = environment.parsed_options
    host = environment.host or NotifyXUser.host
    if urlparse(host).hostname not in LOCAL_HOSTS:
        _abort(environment, f"Refusing to load-test {host}: local stack only.")
        return
    api_key = os.environ.get("NOTIFYX_API_KEY") or _read_key_file()
    if not api_key:
        _abort(environment, "No API key. Run: python load_tests/setup_load_test.py")
        return

    totals = SCENARIOS[options.scenario]
    if totals is not None:
        totals = dict(totals)
        if options.bulk_total is not None:
            totals["bulk"] = options.bulk_total
        if options.otp_total is not None:
            totals["otp"] = options.otp_total
    RUN.start(options.run_id or uuid.uuid4().hex[:8], api_key, totals)

    if not options.skip_provider_check:
        problem = _provider_problem(host)
        if problem:
            _abort(environment, problem)
            return
    budget = (
        "no budget, time-based"
        if totals is None
        else f"{totals['bulk']} bulk + {totals['otp']} OTP"
    )
    print(f"NotifyX run {RUN.run_id}: scenario {options.scenario}, tier {options.tier}, {budget}")
    RUN.started_at = time.monotonic()  # from here the users send and the ramp's clock runs


@events.test_stop.add_listener
def stop_run(environment, **_kwargs) -> None:
    if RUN.run_id:
        print(f"Run id: {RUN.run_id}   Next: python load_tests/measure.py --run {RUN.run_id}")


def _abort(environment, message: str) -> None:
    print(f"ERROR: {message}")
    RUN.aborted = True  # the shape ends the run; no user sends anything
    RUN.run_id = ""
    environment.process_exit_code = 2
    if environment.runner is not None:
        environment.runner.quit()


def _read_key_file() -> str:
    try:
        return KEY_FILE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _provider_problem(host: str) -> str:
    """Send one email and look at which provider a worker used for it.

    A whole batch must never reach a real provider by mistake (load_tests/README.md). Returns
    "" when a worker handled the probe with the fake provider, else what is wrong.
    """
    body = {
        "recipient": f"load-{RUN.run_id}-p0@example.com",
        "template": TEMPLATE_NAME,
        "context": {"run": RUN.run_id},
    }
    try:
        created = requests.post(
            host + NOTIFICATIONS_URL, json=body, headers=RUN.headers, timeout=10
        )
        if created.status_code != 202:
            return (
                f"The probe email was refused with HTTP {created.status_code}. Is the key current?"
            )
        detail_url = f"{host}{NOTIFICATIONS_URL}{created.json()['id']}/"
        deadline = time.monotonic() + 60
        while time.monotonic() < deadline:
            attempts = requests.get(detail_url, headers=RUN.headers, timeout=10).json()["attempts"]
            if attempts:
                provider = attempts[0]["provider"]
                if provider == "fake":
                    return ""
                return (
                    f"The workers use provider {provider!r}, not 'fake'. Start them with "
                    "WORKER_EMAIL_PROVIDER=fake."
                )
            time.sleep(0.5)
    except requests.RequestException as exc:
        return f"The API at {host} did not answer ({type(exc).__name__}). Is it running?"
    return "No worker picked up the probe email within 60 s. Are the workers running?"


class NotifyXUser(HttpUser):
    """One API client. Every second it sends the run's next request: a standard email or an
    OTP. Each request has its own recipient, so the OTP resend cooldown never applies."""

    host = "http://localhost:8001"
    wait_time = constant_throughput(1)

    @task
    def send(self) -> None:
        claimed = RUN.claim()
        if claimed is None:
            return  # the budget is used up; the shape below ends the run
        kind, number = claimed
        RUN.in_flight += 1
        try:
            if kind == "otp":
                self._post(
                    OTP_SEND_URL,
                    {"recipient": f"load-{RUN.run_id}-o{number}@example.com", "purpose": "login"},
                    name="POST /otp/send/",
                )
            else:
                self._post(
                    NOTIFICATIONS_URL,
                    {
                        "recipient": f"load-{RUN.run_id}-b{number}@example.com",
                        "template": TEMPLATE_NAME,
                        "context": {"run": RUN.run_id},
                    },
                    name="POST /notifications/",
                )
        finally:
            RUN.in_flight -= 1

    def _post(self, url: str, body: dict, *, name: str) -> None:
        with self.client.post(
            url, json=body, headers=RUN.headers, name=name, catch_response=True
        ) as response:
            if response.status_code == 202:
                response.success()
            elif response.status_code == 429:
                response.failure("429 rate limited: raise THROTTLE_RATE_* on the API")
            else:
                response.failure(f"HTTP {response.status_code}")


class TierShape(LoadTestShape):
    """How many users run at each moment: the tier's ramp, then its top.

    Locust asks tick() about once a second. It ends the run (returns None) when the scenario's
    budget is sent, or for scenario c when the ramp and the hold time are over.
    """

    def tick(self) -> tuple[int, float] | None:
        options = self.runner.environment.parsed_options
        if RUN.aborted or RUN.finished:
            return None
        if RUN.started_at is None:
            return 1, 1.0  # the checks at the start are still running: one idle user
        elapsed = time.monotonic() - RUN.started_at
        ramp = max(1, options.ramp_seconds)
        if RUN.totals is None and elapsed > ramp + options.hold_seconds:
            return None
        if options.tier == 0:
            return max(1, options.num_users or 1), max(1.0, options.spawn_rate or 1.0)
        first, last = TIERS[options.tier]
        users = first + (last - first) * min(1.0, elapsed / ramp)
        return max(1, round(users)), max(1.0, (last - first) / ramp, first)
