"""gunicorn configuration of the api container (architecture.md §4; phases.md task 6.1).

    gunicorn config.wsgi:application --config config/gunicorn.py

The numbers here are defaults. docker-compose.yml overrides the processes and threads on the
command line (API_WORKERS, API_THREADS), the same way it sets the Celery pools' concurrency.

Database connections: every thread keeps its own (DB_CONN_MAX_AGE), so the API holds up to
workers x threads connections. Keep that, plus the Celery pools, below PostgreSQL's
max_connections (100 by default).
"""

import os

from prometheus_client import multiprocess

bind = "0.0.0.0:8000"  # noqa: S104  (inside the container; compose publishes it on 127.0.0.1)

# Threads, not one request per process: a request mostly waits for PostgreSQL and Redis.
worker_class = "gthread"
workers = 4
threads = 4

# A request never waits for an email provider, so 30 s is far above any healthy request.
timeout = 30
graceful_timeout = 30
keepalive = 5

# The workers' heartbeat files. /tmp can be a slow disk-backed layer in Docker, and a slow
# write there looks like a hung worker.
worker_tmp_dir = "/dev/shm"  # noqa: S108

# No access log: one line per request would flood the output during a load test. Errors
# go to stderr.
accesslog = None
errorlog = "-"


def child_exit(server, worker):
    """A worker process ended: let prometheus_client drop its live gauges (multiprocess mode,
    PROMETHEUS_MULTIPROC_DIR). Counters and histograms of the dead process stay counted."""
    if os.environ.get("PROMETHEUS_MULTIPROC_DIR"):
        multiprocess.mark_process_dead(worker.pid)
