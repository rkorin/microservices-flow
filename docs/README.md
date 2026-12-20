# Project Documentation

This documentation defines the engineering rules, architecture, and operating model for a distributed Python system. It distinguishes implemented components from the intended design; it does not imply a deployed cluster.

All tracked documentation is written in English. Workstation-specific paths and interpreter activation details are kept outside the public repository.
Read `AGENTS.md` and the ignored local `AGENTS.custom.md` before running Python; use only the interpreter invocation recorded there. If local instructions are missing or unusable, resolve the setup rather than guessing another interpreter.

## Start Here

1. [Project rules](PROJECT_RULES.md) — engineering, data, security, and operations constraints.
2. [Architecture](ARCHITECTURE.md) — service boundaries, interactions, and infrastructure responsibilities.
3. [Python development](PYTHON.md) — Python runtime, dependency, packaging, and coding policies.
4. [PostgreSQL database](DATABASE.md) — local database, migration history, and the first schema migration.
5. [Local workflows](LOCAL_WORKFLOWS.md) — local Compose and Kubernetes setup for PostgreSQL, Kafka, and Redis.
6. [Build and deployment](DEPLOYMENT.md) — CI/CD, GitOps, Helm, Kubernetes, and the path from Git to a running release.

## First Day

- [Before cloning](first_day/00-before-clone.md) — access, workstation checks, and Git authentication.
- [Docker Compose setup](first_day/01-new-developer-setup.md) — start and verify Metronome, PostgreSQL, Kafka, and Redis; inspect the database and stop the stack.
- [Local Kubernetes setup](first_day/02-new-developer-setup-kubernetes.md) — clone, PostgreSQL/Kafka/Redis Helm deployment, database inspection, and lifecycle.

## Microservices

- [Metronome](microservices/metronome.md) — scheduling design and verification requirements for `hyperliquid.read_symbols` and `rpc.gas`, including the PostgreSQL schema, Redis projection, Kafka contracts, and deployment.

## Project Direction

The project is a data-oriented Python system composed of independently deployable containerized services on a multi-node Kubernetes cluster. The design keeps domain logic separate from external integrations and infrastructure adapters.

The platform foundations selected so far are Kubernetes, Kafka, a single PostgreSQL instance, Redis, Docker/OCI images, Helm, Argo CD, and OpenTelemetry. The local Kafka and Redis images are pinned in Compose and Helm; production service boundaries, topology, storage, registry, and environment configuration remain to be decided.

## Decisions and Open Questions

- Argo CD is the GitOps controller.
- Helm is the packaging and deployment format for Kubernetes workloads.
- OpenTelemetry is the instrumentation foundation for traces, metrics, and logs; the storage and visualization backends remain to be selected.
- Kafka handles asynchronous events; PostgreSQL is the durable source of truth; Redis is used only for explicitly bounded ephemeral or cache use cases.
- Metronome uses Python 3.12.16 locally and in its container, with pinned service dependencies. Local invocation details are intentionally excluded from the public repository.
