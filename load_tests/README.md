# Load tests

Locust scenarios for NotifyX arrive in Phase 6 (`locustfile.py`, scenarios 0 and A–D).
See [testing-strategy.md §13](../documentation/testing-strategy.md).

Rules:

- Run only against the local compose stack, with `EMAIL_PROVIDER=fake`. Never load-test through SES.
- Record every run (hardware, configuration, commands, raw numbers) in
  `documentation/benchmarks.md`. Don't claim numbers from anywhere else.
