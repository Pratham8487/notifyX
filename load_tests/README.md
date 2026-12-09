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
