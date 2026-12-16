# One image for every NotifyX process (Phase 6 task 6.1): the API on gunicorn (the default
# command), and the Celery workers, the outbox relay and beat (docker-compose.yml sets their
# commands).
# Rebuild after a code change:  docker compose build api
#
# Two stages: pip and its caches stay in the first one, the final image gets only the
# installed packages and the code.

# ---- Stage 1: install the packages into a virtual environment ----
FROM python:3.14-slim AS builder

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# Dependencies only, so a code change doesn't reinstall them.
COPY requirements/ requirements/
RUN pip install -r requirements/production.txt

# ---- Stage 2: the image that runs ----
FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

# Never run as root.
RUN useradd --create-home --uid 1000 notifyx

WORKDIR /app

COPY --from=builder /opt/venv /opt/venv
COPY . .

USER notifyx

EXPOSE 8000

# The API. Without DJANGO_SETTINGS_MODULE it loads production settings (config/wsgi.py).
CMD ["gunicorn", "config.wsgi:application", "--config", "config/gunicorn.py"]
