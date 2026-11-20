# NotifyX --- Scalable Asynchronous Email Notification Platform

> A centralized notification service built with Python, Django REST
> Framework, Celery, Redis and PostgreSQL.

**Project type:** Backend engineering / distributed systems portfolio
project\
**Primary goal:** Build a centralized service that allows multiple
applications to send emails through a single API, while keeping
time-sensitive OTPs responsive and general emails reliably processed.

------------------------------------------------------------------------

## 1. Project overview

### What we are building

NotifyX is a centralized notification service that allows multiple
applications to send emails through a single API.

For example:

-   An e-commerce application sends order receipts.
-   An authentication service sends login OTPs.
-   A SaaS application sends password reset emails.
-   A marketing application sends newsletters.

All these applications use the same notification infrastructure.

------------------------------------------------------------------------

## 2. Recommended technology stack

Since the project is intended to demonstrate Python backend engineering
skills, the recommended stack is:

  Component            Technology             Purpose
  -------------------- ---------------------- -----------------------------
  Backend API          Django + DRF           REST APIs
  Database             PostgreSQL             Notification records
  Message broker       Redis                  Queue management
  Background workers   Celery                 Asynchronous processing
  Cache                Redis                  OTP storage and rate limits
  Email templates      Jinja2                 Dynamic email rendering
  Email provider       Amazon SES             Actual email delivery
  Containerization     Docker                 Consistent deployment
  Monitoring           Prometheus + Grafana   System monitoring
  Testing              Pytest                 Automated testing

We will use Django REST Framework rather than introducing another web
framework unnecessarily.

------------------------------------------------------------------------

## 3. System architecture

This is the most important part of the project. We want to demonstrate
how different backend components communicate with each other.

### NotifyX architecture flow

The following Mermaid diagram is embedded directly in this Markdown
file. GitHub renders Mermaid code blocks as diagrams, so the
architecture remains editable alongside the documentation.

``` mermaid
flowchart TD
    A["Client Applications<br/>E-commerce · Authentication<br/>SaaS · Marketing"]
    B["Django REST Framework<br/>Authentication · Validation<br/>Rate Limiting · Notification API"]
    C[("PostgreSQL<br/>Notifications · Templates<br/>Delivery Records · Outbox")]
    D[("Redis<br/>OTP TTL · Rate Limits<br/>Celery Broker")]
    E["Celery Task Routing"]
    F["High Priority<br/>OTP Worker Pool"]
    G["Low Priority<br/>Bulk Email Worker Pool"]
    H["Email Provider<br/>Amazon SES / SMTP"]
    I["Provider Webhooks<br/>Delivered · Bounced · Complained"]

    A -->|"REST API"| B
    B --> C
    B --> D
    C -. "Outbox publisher" .-> E
    D --> E
    E --> F
    E --> G
    F --> H
    G --> H
    H --> I
    I --> C
```

### Architecture components

1.  **Client Applications:** E-commerce, authentication, SaaS and
    marketing applications integrate with NotifyX.
2.  **Django REST Framework:** Handles authentication, validation, rate
    limiting and notification APIs.
3.  **PostgreSQL:** Stores notifications, templates, delivery records
    and outbox events.
4.  **Redis:** Handles OTP time-to-live (TTL), rate limits and the
    Celery message broker.
5.  **Celery Task Routing:** Routes jobs to the appropriate worker
    queues.
6.  **OTP Worker:** A dedicated high-priority worker pool for
    time-sensitive OTP emails.
7.  **Bulk Email Worker:** A separate worker pool for receipts,
    newsletters and other general emails.
8.  **Email Provider:** Amazon SES or SMTP performs actual email
    delivery.
9.  **Provider Webhooks:** Report delivery, bounce and complaint events.

### Important architecture decision: separate worker pools

We should use separate worker pools for OTP and bulk emails, rather than
relying only on message priority. This gives OTP processing dedicated
capacity even when bulk traffic is high.

Celery supports queue routing and priority configuration. Redis priority
handling has some limitations, so we should understand its behavior
rather than assume strict priority ordering.

### Transactional Outbox Pattern

Imagine PostgreSQL successfully saves a notification, but Redis goes
down before the task is published. Without an outbox, that notification
can remain stuck.

An outbox lets us persist the notification and its publish event in the
same database transaction, then publish it asynchronously.

### Delivery guarantees and duplicate protection

We should not claim exactly-once email delivery. Network failures can
cause duplicate sends even when our application is idempotent.

We will implement at-least-once processing with duplicate protection and
track the provider's message ID.

### OTP security

-   Avoid logging OTP values.
-   Do not store plaintext OTPs in Redis.
-   The delivery worker needs access to the code, so the queued payload
    must also be protected.
-   Invalidate older OTP challenges.
-   Avoid delivering a code after its expiry.

------------------------------------------------------------------------

## 4. Features we should implement

The project is divided into six milestones.

### Phase 1 --- Core notification service

**Goal: Foundation**

-   [ ] Django project setup
-   [ ] PostgreSQL integration
-   [ ] Notification model and APIs
-   [ ] Email template management
-   [ ] Basic email sending

### Phase 2 --- Asynchronous processing

-   [ ] Configure Redis and Celery
-   [ ] Create OTP and bulk email queues
-   [ ] Dedicated Celery workers
-   [ ] Implement task routing
-   [ ] Test asynchronous delivery

### Phase 3 --- Secure OTP service

-   [ ] Cryptographically secure six-digit OTP generation
-   [ ] Hashed OTP storage in Redis
-   [ ] Configurable OTP expiry
-   [ ] OTP verification API
-   [ ] Rate limiting and attempt limits
-   [ ] OTP invalidation and resend handling

### Phase 4 --- Reliability and fault tolerance

-   [ ] Exponential backoff
-   [ ] Maximum retry limits
-   [ ] Dead-letter queue
-   [ ] Idempotent task processing
-   [ ] Transactional outbox pattern
-   [ ] Provider failure handling

### Phase 5 --- Monitoring and tracking

-   [ ] Notification status tracking
-   [ ] Provider webhook integration
-   [ ] Delivery and bounce tracking
-   [ ] Structured application logs
-   [ ] Prometheus and Grafana metrics

### Phase 6 --- Production readiness

-   [ ] Docker and Docker Compose
-   [ ] Automated unit and integration tests
-   [ ] Load testing
-   [ ] API documentation
-   [ ] CI/CD pipeline
-   [ ] Cloud deployment

------------------------------------------------------------------------

## 5. Database design

Recommended initial models:

  Model                   Responsibility
  ----------------------- -------------------------------------
  `Notification`          Main email notification record
  `EmailTemplate`         Reusable email templates
  `NotificationAttempt`   Every delivery attempt
  `OutboxEvent`           Reliable event publishing
  `ProviderEvent`         Webhook events from email providers
  `APIClient`             Applications using NotifyX

### Notification statuses

Successful progression:

`PENDING → QUEUED → PROCESSING → SENT → DELIVERED`

Failure and terminal states:

`FAILED`, `BOUNCED`, `CANCELLED`

We should distinguish `SENT` from `DELIVERED`:

-   **SENT:** The email provider accepted the request.
-   **DELIVERED:** A delivery event was reported by the provider.

------------------------------------------------------------------------

## 6. API endpoints

Our service should expose APIs that another application can easily
integrate.

  Method   Endpoint                        Purpose
  -------- ------------------------------- -------------------------
  POST     `/api/v1/notifications/`        Send email
  GET      `/api/v1/notifications/{id}/`   Get notification status
  GET      `/api/v1/notifications/`        List notifications
  POST     `/api/v1/otp/send/`             Generate and send OTP
  POST     `/api/v1/otp/verify/`           Verify OTP
  POST     `/api/v1/templates/`            Create email template
  GET      `/api/v1/analytics/`            Delivery statistics
  POST     `/api/v1/webhooks/email/`       Receive provider events

### Example notification request

``` json
{
  "recipient": "user@example.com",
  "template": "order_receipt",
  "priority": "normal",
  "context": {
    "customer_name": "John",
    "order_id": "ORD-1001",
    "amount": 2500
  }
}
```

The client receives a notification ID immediately. It doesn't have to
wait for the email provider to finish processing.

------------------------------------------------------------------------

## 7. What makes this project impressive on a resume?

Simply implementing Django + Celery + Redis is not enough. We should
demonstrate the engineering decisions and test the system under
realistic workloads.

### Engineering metrics to measure

  Engineering metric         What we demonstrate
  -------------------------- --------------------------------------------------
  API response latency       API doesn't wait for email delivery
  Queue processing latency   OTPs are processed quickly
  Throughput                 Emails processed per second
  Retry success rate         Recovery from temporary provider failures
  Duplicate rate             Idempotency effectiveness
  Queue isolation            Bulk traffic doesn't consume OTP worker capacity

We should run an experiment with, for example, 10,000 bulk emails and
100 OTP requests, then measure OTP processing latency while bulk workers
are busy.

**These are test targets, not results to claim before testing.**

------------------------------------------------------------------------

## 8. Resume description

Once we complete and test the project, we can add something like this to
the resume.

### NotifyX -- Scalable Asynchronous Email Notification Service

**Technologies:** Python, Django REST Framework, Celery, Redis,
PostgreSQL, Amazon SES, Docker

-   Designed and developed a centralized asynchronous email notification
    platform supporting time-sensitive OTPs and high-volume
    transactional emails.
-   Implemented priority-based task routing with dedicated Celery worker
    pools to isolate critical OTP delivery from bulk email workloads.
-   Developed secure OTP generation and verification using Python's
    `secrets` module, Redis TTL-based storage, and rate limiting.
-   Implemented reliable message processing using transactional outbox,
    idempotency, exponential backoff, and dead-letter queues.
-   Integrated Amazon SES for email delivery and provider webhooks for
    delivery status, bounce tracking, and failure monitoring.
-   Containerized the application using Docker and implemented automated
    testing and performance benchmarking.

**Important:** These are proposed resume bullets. We will only retain
claims corresponding to features actually implemented and tested.

------------------------------------------------------------------------

## 9. Estimated project timeline

Suggested timeline:

  Week     Target
  -------- -------------------------------------------
  Week 1   Django APIs, database and email templates
  Week 2   Redis, Celery and priority queues
  Week 3   OTP generation, verification and security
  Week 4   Retries, outbox, idempotency and DLQ
  Week 5   Webhooks, monitoring and testing
  Week 6   Docker, deployment and documentation

Approximately **4--6 weeks** at a consistent development pace.

### Amazon SES development note

Amazon SES accounts start in a sandbox, where sending is restricted to
verified recipients and 200 messages per 24 hours. We can develop and
test within those limits before requesting production access.

------------------------------------------------------------------------

## 10. Let's start building it

We should follow an actual software development workflow rather than
writing the entire application in one go.

### Milestone 1: Project foundation

**First deliverable**

1.  Create the GitHub repository `notifyx`.
2.  Set up Django and Django REST Framework.
3.  Configure PostgreSQL.
4.  Create modular Django applications.
5.  Configure Docker Compose.
6.  Implement the initial notification model.
7.  Create the first notification API.

### Proposed project structure

``` text
notifyx/
├── config/
│   ├── settings/
│   ├── urls.py
│   └── celery.py
├── apps/
│   ├── notifications/
│   ├── otp/
│   ├── templates/
│   ├── providers/
│   └── analytics/
├── tests/
├── docker/
├── docker-compose.yml
├── Dockerfile
├── requirements/
├── .env.example
└── README.md
```

### Development recommendation

Don't skip the fundamentals and jump directly into Celery. First
understand how a notification is created, stored, and tracked. Then
introduce Redis and background processing. This will make it much easier
to understand the complete architecture in technical interviews.

------------------------------------------------------------------------

## Reference links

-   [System Design Interview: Notification System CheatSheet ---
    ADevGuide](https://adevguide.com/system-design/cheatsheets/notification-system-design-interview-cheatsheet/)
-   [Celery documentation](https://docs.celeryq.dev/)
-   [AWS Prescriptive
    Guidance](https://docs.aws.amazon.com/prescriptive-guidance/)
-   [Amazon Simple Email Service
    documentation](https://docs.aws.amazon.com/ses/)
-   [GitHub Docs: Creating diagrams with
    Mermaid](https://docs.github.com/en/get-started/writing-on-github/working-with-advanced-formatting/creating-diagrams)

------------------------------------------------------------------------

**Project name:** NotifyX\
**Project objective:** Demonstrate practical Python backend engineering,
asynchronous processing, queue management, security, reliability,
observability and distributed-systems design.
