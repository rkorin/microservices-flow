# Project Rules

These rules apply to every service and environment. Change them deliberately and consistently rather than adding undocumented service-specific exceptions.

## 1. Architecture and Boundaries

- A service owns one bounded business context and its data.
- A service must not read or write another service's tables, schema, or Redis keys directly. Use the owning service's API or published events.
- Do not split the system into microservices for their own sake. Each service needs a clear reason to exist, such as independent ownership, scaling, reliability, or lifecycle requirements.
- Use synchronous requests when the caller needs an immediate response. Use Kafka for durable asynchronous processing and events between data owners.
- Avoid cyclic synchronous dependencies. Define bounded timeouts and explicit behavior when a dependency is unavailable.
- Business logic must not depend on Kubernetes, a Kafka client, a SQL session, or an HTTP framework. Keep infrastructure adapters at application boundaries.

## 2. Data and Reliability

- PostgreSQL is the source of truth for durable business data. Each service owns its schema, migrations, retention, and deletion rules.
- Redis must not be the only copy of important data. Use it only with an explicit purpose, expiry/invalidation policy, and defined behavior when the cache is lost.
- Treat Kafka delivery as at-least-once. Every consumer must safely handle duplicate delivery; do not assume end-to-end exactly-once behavior.
- For a transaction that updates PostgreSQL and publishes an event, use a transactional outbox or another verified mechanism that prevents losing the event between commit and publish.
- Events have an owner, schema version, event identifier, creation time, and correlation identifiers. Check schema compatibility before release.
- Bound retries by count or time, use delayed backoff with jitter, and make operations idempotent. After retry exhaustion, route the message to a visible error/reprocessing path.
- Do not hide errors with broad exception handling, empty responses, or success-shaped defaults. Log useful context and return an appropriate error.

## 3. Python and Dependencies

- Read the ignored `AGENTS.custom.md` before running Python, and use only its documented Python invocation and project Conda environment. Do not change the reference environment or create a second project environment.
- Keep public runtime and dependency requirements aligned with the established Python environment, CI, and production container.
- Declare project dependencies and package metadata in the project's tracked manifest and lock files. Update them intentionally and review the resulting changes.
- Production containers install only runtime dependencies; never copy a developer's local environment into an image.
- Use the same formatter, linter, type checker, and test commands in local development and CI. Record the canonical commands in the project manifest and documentation when the code scaffold is introduced.
- Add a dependency only for a demonstrated need. Do not add competing HTTP, ORM, dependency-injection, or configuration frameworks speculatively.

See [Python development](PYTHON.md) for language and packaging rules. Local interpreter activation is intentionally documented only in the ignored workstation instructions.

## 4. APIs and Events

- External and internal APIs have explicit input/output schemas, validation, and versioned contracts.
- Every network call has a timeout. Infinite waits and unconditional retries are prohibited.
- Kafka schema changes must support rolling deployment: release a compatible consumer before a producer; remove old fields in a separate step.
- Keep API and event contracts beside their implementation or in a dedicated contracts directory, and validate them in CI.
- Do not place secrets, tokens, full sensitive payloads, or unnecessary personal data in events, logs, or metrics.

## 5. Security and Configuration

- Never commit secrets, bake them into Docker images, or write them to logs. Kubernetes secrets must be supplied through an approved secret-manager integration.
- Pass ordinary configuration through environment variables or mounted configuration objects. Defaults must not accidentally expose a service publicly or disable security checks.
- Give each service the minimum required permissions: a dedicated service account and database role, restricted network access, and no privileged container.
- Run images as non-root with a minimal runtime layer and without development tools or compilers in production.
- Pin dependencies and images reproducibly and scan them in CI. Do not resolve a vulnerability through unreviewed bulk upgrades.

## 6. Kubernetes and Operations

- Kubernetes manages container lifecycle. Services must not run shell scripts to restart other services or modify the cluster.
- Define readiness and liveness probes for every service. Readiness reports ability to serve traffic; liveness must not cause restarts merely because an external dependency is temporarily unavailable.
- Set resource requests/limits based on measurements or conservative estimates. Define shutdown behavior, SIGTERM handling, and graceful termination time.
- Spread critical replicas across nodes where cluster capacity allows. Define storage, backup, and recovery for stateful workloads.
- Write structured logs to stdout/stderr. Provide metrics, traces, and request/message correlation through the OpenTelemetry-based observability stack.
- Manage deployment and environment configuration through Git. Direct production edits through `kubectl edit` are not the standard operating process.

## 7. Change Quality

- Test business rules, error boundaries, and idempotency where applicable.
- CI validates formatting, lint, types, tests, container builds, and relevant dependency and contract checks.
- Version database migrations and keep them compatible with rolling deployment of old and new application versions.
- Update architecture, local development, configuration, and operations documentation with behavior changes.
- Never commit virtual environments, caches, local data, secrets, built images, or temporary artifacts.
