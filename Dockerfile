# Development image for the Celery workers (Phase 2 task 2.4).
# Phase 6 (task 6.1) turns it into the multi-stage production image with gunicorn.
# Rebuild after a code change:  docker compose up -d --build worker-otp worker-bulk

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so a code change doesn't reinstall them.
COPY requirements/ requirements/
RUN pip install -r requirements/production.txt

COPY . .

# Never run as root.
RUN useradd --create-home --uid 1000 notifyx
USER notifyx
