# Architecture

## Goal

The system consists of custom Python services and infrastructure components deployed as containers to a Kubernetes cluster spanning multiple computers. Treat it as a distributed system: account for network latency, duplicate delivery, partial failures, and temporary node unavailability.

## Platform Components

- **Kubernetes** — schedules and restarts containers, manages configuration, and provides in-cluster service discovery.
- **Kafka** — asynchronous event and work transport. Use KRaft for the initial production Kafka deployment; decide quorum, replication, disks, and placement based on actual node count and availability requirements.
- **Metronome** — loads durable schedule definitions from PostgreSQL into Redis, checks cached schedules, and sleeps until the next job for at most two minutes. It reloads expired or missing entries and publishes Kafka signals: `hyperliquid.read_symbols` goes to `hyperliquid`, `rpc.gas` goes to `rpc`. It does not execute domain work. The service and local deployment definitions are implemented; production deployment remains to be validated. See the [Metronome design](microservices/metronome.md).
- **Market-data service (proposed)** — owns Hyperliquid reads and their resulting market data. It consumes `hyperliquid.read_symbols` messages from Kafka topic `hyperliquid`; Metronome knows only the job contract, not this service's internals.
- **RPC reader (proposed, separate service)** — consumes `rpc` topic messages such as `rpc.gas`; owns RPC calls, provider policy, domain data, and recovery. It is independent of Metronome's process and implementation, while its scheduled job types are registered in Metronome. Metronome neither calls nor monitors the reader.
- **PostgreSQL** — durable relational storage. Run one PostgreSQL instance in a Kubernetes StatefulSet with a persistent volume claim. PostgreSQL is intentionally not horizontally scaled or configured for HA; application services and workers use the other cluster nodes.
- **Redis** — cache, rate limiting, or explicitly temporary data with a defined lifetime. Recovery must not depend on cache durability unless that requirement is separately approved and documented.
- **Container registry** — stores immutable images published by CI. Select the registry before configuring delivery.
- **Argo CD** — the selected GitOps controller; it reconciles the desired state from Git with the Kubernetes cluster.
- **Helm** — the selected packaging format for Kubernetes workloads and environment-specific values.
- **OpenTelemetry** — the selected instrumentation foundation for logs, metrics, and traces. Choose the collection, storage, and visualization backends before implementation.

Run workloads as Docker-compatible OCI containers. Docker Compose may support local dependency development, but it does not replace the Kubernetes production deployment.

## Local Development Topology

The local Compose and Helm setups use one Kafka broker/controller in KRaft mode and one Redis instance with persistence disabled. Kafka runs without replication or durable storage; Redis is an unauthenticated, ephemeral cache. These configurations are isolated to local development and must not be used as production or shared-cluster defaults.

## Service Communication

1. Synchronous client requests enter through an HTTP API/gateway and are routed to the service that owns the operation.
2. Use Kafka for events and background processing that does not require an immediate synchronous response.
3. A service publishes an event after the fact is committed by its data owner. An event is not permission for another service to modify that owner's tables.
4. Each consumer has a clear responsibility, bounded concurrency, a retry policy, and safe duplicate handling.
5. Store contract schemas and compatibility rules in Git and validate them in CI. Add a schema registry only when producer/consumer count and compatibility requirements justify one.

Avoid synchronous chains through multiple services for one user operation unless necessary. Kafka is not a database, and Redis is not a shared cross-service data store.

## Data Ownership

- Each bounded context has one owner responsible for its tables, migrations, API, and events.
- Prefer a separate PostgreSQL database/schema and role per service; decide the exact isolation level during implementation. Even if services share a PostgreSQL cluster initially, they must not share tables or credentials.
- Use a separate service account and database role for each service. Only the owning workload receives its database secret.
- Use an outbox for an atomic write to a service's own database and Kafka publication. Do not introduce distributed transactions between services by default.

The initial PostgreSQL credential is for bootstrap and migrations. Application services must receive separate least-privilege database roles when they are added.

## Proposed Repository Layout

Finalize the layout when the scaffold is created. Prefer a monorepo with explicit service boundaries and shared contracts:

```text
services/
  <service-name>/
    pyproject.toml
    src/<service_package>/
    tests/
contracts/
  events/
deploy/
  helm/
    kafka/
      templates/
    postgres/
      files/
        migrations/
          0001_create_symbols.sql
      templates/
    redis/
      templates/
docs/
pyproject.toml          # shared tooling/workspace, if adopted
compose.yaml            # local dependency/debug mode only
```

A shared package may contain stable technical primitives and contract types, but must not become hidden shared business logic. Changes to shared contracts need a clear release order and consumer validation.

## Multi-Node Placement

- Before production, define the minimum node count, failure domains, inter-node networking, CNI, ingress, DNS, block/volume storage, registry, and backup target.
- Use topology spread constraints, anti-affinity, and disruption budgets for critical replicas when cluster capacity allows.
- Scale a domain service with replicas of the same data owner. Kafka consumer replicas in one consumer group share partitions; independent groups receive independent copies. RPC-heavy services must coordinate provider-wide rate/concurrency budgets across replicas and partition work to avoid duplicate calls.
- Kafka and PostgreSQL need persistent volumes, a defined storage class, a recovery plan, and tested failure handling. PostgreSQL remains a single instance: losing its node causes database downtime until that instance is recovered. Multiple nodes primarily provide capacity and resilience for custom application services.
- Choose single-node or HA Redis only after deciding whether the application can lose its data.
- Do not set fixed replica counts, retention, or disk sizes before estimating traffic, data volume, and recovery requirements.

## Decisions Required Before Implementation

- Product purpose and initial bounded contexts/services.
- External API and authentication/authorization model.
- Kafka contract format and schema storage/validation approach.
- Production target versions of Python, Kafka, PostgreSQL, Redis, Kubernetes, and base OCI images.
- Storage and backup/restore procedures for the single PostgreSQL instance, Kafka, and Redis.
- Container registry, CI platform, GitOps repository, and secret manager.
- Availability targets, RPO/RTO, expected load, and data-retention requirements.
