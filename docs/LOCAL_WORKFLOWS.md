# Local Development and Deployment Workflows

This project supports two local modes for its infrastructure dependencies:

- **Fast local development:** run PostgreSQL, a single-broker Kafka instance, and Redis in Docker Compose.
- **Kubernetes validation:** run those dependencies in a local Kubernetes cluster through Helm.

The repository also contains Metronome. The single-broker Kafka and non-persistent Redis configurations are for local development, not production.

The local Kubernetes distribution and its default StorageClass are workstation choices. Check the active `kubectl` context before changing cluster resources.

## 1. Start Local Dependencies with Docker Compose

1. Copy `.env.example` to `.env` and set a local PostgreSQL password.
2. On first setup, or after adding migrations, prepare the database schema:

   ```powershell
   docker compose run --rm migrate
   ```

   This starts PostgreSQL as a dependency, waits for it to be healthy, and applies pending migrations. It does not start Kafka or Redis.
3. Start all local dependencies:

   ```powershell
   docker compose up -d postgres kafka redis
   ```

4. Confirm all three containers are healthy in Docker Desktop. Connect DBeaver to PostgreSQL at `127.0.0.1:POSTGRES_HOST_PORT`; host-side Kafka clients use `localhost:KAFKA_HOST_PORT`, and Redis clients use `localhost:REDIS_HOST_PORT`.
5. When finished, stop the stack:

   ```powershell
   docker compose down
   ```

The PostgreSQL named volume preserves database data. Local Kafka broker data and Redis cache contents are ephemeral and are not preserved. Docker Compose mode does not validate Kubernetes scheduling, probes, service discovery, or Helm configuration.

## Metronome

Read `AGENTS.md` and the ignored `AGENTS.custom.md` and use only the recorded Python invocation for host-side development. Install and test the service as described in [Python development](PYTHON.md).

Start the local service and its prerequisites with:

```powershell
docker compose up -d --build metronome
docker compose logs metronome
```

Compose runs the migrations and creates the `hyperliquid`, `rpc`, and `metronome.errors` topics before starting Metronome. The Compose database credential is for local development only. No domain consumer is started. Metronome exposes `/live` and `/ready` on container port 8080; readiness requires a complete error-free check. A one-hour error pause follows five consecutive reported errors.

The service's normal tests skip integration and real-clock smoke tests. To enable integration tests, use a separate, disposable migrated stack with the three required Kafka topics; set `METRONOME_INTEGRATION=1`, `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `REDIS_HOST`, `REDIS_PORT`, and `KAFKA_BOOTSTRAP_SERVERS`, then run the test command from [Python development](PYTHON.md). These tests delete the named Metronome cache keys and publish test messages, so never point them at a shared stack. To observe a running Metronome for 125 seconds, set `METRONOME_SMOKE=1` and `KAFKA_BOOTSTRAP_SERVERS` and run the smoke test in isolation.

For Kubernetes, first deploy the PostgreSQL, Kafka, and Redis charts and ensure their migration and topic Jobs complete. Build and publish the Metronome image, provision its database credentials in the `metronome-postgres` Secret, and install `deploy/helm/metronome` with the image and connection settings appropriate for the cluster. The chart uses one replica and `Recreate`; do not run a second instance concurrently. Production requires a dedicated least-privilege database role and appropriate Kafka and Redis security.

## 2. Deploy the System to Local Kubernetes

The PostgreSQL chart deploys one StatefulSet replica with a persistent volume claim and an internal ClusterIP Service. The Kafka chart deploys one KRaft broker/controller with ephemeral storage; Redis is a single ephemeral cache instance. These Kafka and Redis charts are local-development charts, not production HA configurations.

Check the cluster and storage first:

```powershell
kubectl config current-context
kubectl get nodes
kubectl get storageclass
```

## 3. First-Time Setup from Git

Prerequisites: Git, Docker, a running local Kubernetes cluster, `kubectl`, Helm, and a default StorageClass (or a deliberate `persistence.storageClassName` override).

1. Clone the repository and enter its root directory.
2. Copy `.env.example` to `.env`; replace the placeholder password.
3. Confirm `kubectl config current-context` points to the intended local cluster.
4. Create/update the namespace and Kubernetes secret from the local `.env` file:

   ```powershell
   kubectl create namespace microservices-flow --dry-run=client -o yaml | kubectl apply -f -
   kubectl create secret generic postgres-credentials --namespace microservices-flow --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -
   ```

5. Install or upgrade the PostgreSQL release:

   ```powershell
   helm upgrade --install postgres deploy/helm/postgres --namespace microservices-flow --create-namespace --set auth.existingSecret=postgres-credentials --wait
   ```

6. Install the local Kafka and Redis releases:

   ```powershell
   helm upgrade --install kafka deploy/helm/kafka --namespace microservices-flow --create-namespace --wait
   helm upgrade --install redis deploy/helm/redis --namespace microservices-flow --create-namespace --wait
   ```

Helm creates the PostgreSQL resources and runs the migration Job, including the Metronome schema and seed rows. The Kafka release creates the three Metronome topics. Applications in the namespace connect to Kafka at `kafka:19092` and Redis at `redis:6379`. Inspect the releases and pods before connecting:

```powershell
helm status postgres --namespace microservices-flow
helm status kafka --namespace microservices-flow
helm status redis --namespace microservices-flow
kubectl get pods,pvc,services --namespace microservices-flow
```

For host-side debugging, open a separate terminal for each required port-forward after the releases are ready:

```powershell
kubectl port-forward --namespace microservices-flow service/postgres 5432:5432
kubectl port-forward --namespace microservices-flow service/kafka 9092:9092
kubectl port-forward --namespace microservices-flow service/redis 6379:6379
```

Do not run Compose services on the same host ports at the same time. Do not expose PostgreSQL, Kafka, or Redis with a public LoadBalancer or NodePort.

## 4. Update from Git

For a local Kubernetes installation:

1. Review the incoming migration and deployment changes.
2. Update the checkout with `git pull --ff-only`.
3. Re-run the PostgreSQL, Kafka, and Redis `helm upgrade --install` commands from the first-time setup.

The Helm migration Job is recreated for an install/upgrade. Each migration checks its recorded ID and skips work already committed. Database changes and their migration record share a transaction; a failed migration rolls back that migration's changes.

Before a nontrivial schema change, take and verify a database backup. Prefer backward-compatible, additive migrations that allow old and new application versions to overlap. Never delete the PVC as an update or troubleshooting step.

For the shared GitOps environment, push the reviewed change; CI builds and publishes immutable images, and Argo CD reconciles the desired release from Git. Do not use local Helm commands against a production context.
