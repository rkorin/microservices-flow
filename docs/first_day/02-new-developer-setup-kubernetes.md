# First Day: Local Kubernetes Setup

Use this guide to deploy PostgreSQL, Kafka, and Redis to your local Kubernetes cluster with Helm. These are local-development instances, not production deployments.

## 1. Clone and Inspect the Repository

Replace the placeholder with the repository URL provided by the team:

```powershell
git clone <company-repository-url>
Set-Location <repository-directory>
code .
```

Before changing files, read `AGENTS.md`, `docs/README.md`, `docs/DATABASE.md`, and `docs/LOCAL_WORKFLOWS.md`.

Host Python is not required for this dependency-only setup. For Metronome development, read the ignored `AGENTS.custom.md` and use only its recorded project Python invocation. If it is missing or fails, resolve the local setup rather than guessing another interpreter.

## 2. Create Local Configuration

Copy the example environment file and replace the placeholder password with a local-only value.

PowerShell:

```powershell
Copy-Item .env.example .env
```

macOS/Linux:

```sh
cp .env.example .env
```

Do not commit `.env`, paste its contents into an issue, or reuse a production password. The checked-in `.env.example` contains placeholders, not credentials.

Install DBeaver Community from the company-approved software source, or use the company's standard PostgreSQL GUI client.

## 3. Verify the Local Kubernetes Cluster

Confirm that `kubectl` points to the intended local cluster and that storage is available:

```powershell
kubectl config current-context
kubectl get nodes
kubectl get storageclass
```

Do not continue if the current context is a shared or production cluster. The cluster needs a default StorageClass, or use the StorageClass name provided by the team with the chart's `persistence.storageClassName` setting.

## 4. Create the Namespace and Credentials

Create the project namespace and its local PostgreSQL credential Secret from `.env`:

```powershell
kubectl create namespace microservices-flow --dry-run=client -o yaml | kubectl apply -f -
kubectl create secret generic postgres-credentials --namespace microservices-flow --from-env-file=.env --dry-run=client -o yaml | kubectl apply -f -
```

The secret is for local development only. Never copy production credentials or kubeconfig files to your workstation.

## 5. Install the Local Dependencies

Install PostgreSQL:

```powershell
helm upgrade --install postgres deploy/helm/postgres --namespace microservices-flow --create-namespace --set auth.existingSecret=postgres-credentials --wait
```

If the team provided a non-default StorageClass, add `--set persistence.storageClassName=NAME`, replacing `NAME` with the approved class.

Helm creates the persistent database resources and runs the migration Job after the database is ready. Already-recorded migration IDs are skipped.

Install the single-broker Kafka and ephemeral Redis releases:

```powershell
helm upgrade --install kafka deploy/helm/kafka --namespace microservices-flow --create-namespace --wait
helm upgrade --install redis deploy/helm/redis --namespace microservices-flow --create-namespace --wait
```

These charts are for local development only. Kafka is a single KRaft broker with ephemeral storage; Redis has no persistence or authentication. Do not use these configurations for a shared or production cluster.

## 6. Connect and Confirm It Is Ready

Check the releases, pods, services, and PostgreSQL persistent volume claim:

```powershell
helm status postgres --namespace microservices-flow
helm status kafka --namespace microservices-flow
helm status redis --namespace microservices-flow
kubectl get pods,pvc,services --namespace microservices-flow
```

Setup is complete when all three Helm releases report `STATUS: deployed`, pods `postgres-0`, `kafka-0`, and the Redis pod are `1/1 Running`, and the PostgreSQL PVC is `Bound`. The migration hook Job is automatically deleted after success, so it may not appear in `kubectl get jobs`; this is expected.

For a GUI database client, use a separate terminal and keep port-forward running while you work:

```powershell
kubectl port-forward --namespace microservices-flow service/postgres 5432:5432
```

In DBeaver, use the same local PostgreSQL connection settings described in [Docker Compose setup](01-new-developer-setup.md), with host `127.0.0.1` and port `5432`. Test the connection, then expand `Schemas > public > Tables`. Right-click `migrations` and choose **View Data > All Rows**; expect a row with ID `0001`. The `symbols` table should also appear and will be empty until data is inserted. Do not expose PostgreSQL through a public LoadBalancer or NodePort.

Applications running inside this namespace should connect to Kafka at `kafka:19092` and Redis at `redis:6379`. For optional host-side debugging, use separate terminals for the following port-forwards:

```powershell
kubectl port-forward --namespace microservices-flow service/kafka 9092:9092
kubectl port-forward --namespace microservices-flow service/redis 6379:6379
```

Do not run a Compose instance using the same local ports while these port-forwards are active.

If installation or migration fails, inspect the pod, events, and failed migration Job:

```powershell
kubectl describe pod --namespace microservices-flow postgres-0
kubectl get events --namespace microservices-flow --sort-by=.lastTimestamp
kubectl get jobs,pods --namespace microservices-flow
kubectl logs job/postgres-migrate --namespace microservices-flow
```

Do not delete the PostgreSQL PVC to troubleshoot; it contains the database data.

These steps start PostgreSQL, Kafka, and Redis; they do not start Metronome. See [Local workflows](../LOCAL_WORKFLOWS.md) for the service.

## 7. Stop and Start Local Kubernetes PostgreSQL

Stop each port-forward with `Ctrl+C` when host-side access is no longer needed. The pods remain running in the local cluster.

Stop or start the local Kubernetes cluster using the controls for your installed Kubernetes distribution. Do not delete the PostgreSQL PVC to stop the service; it contains the database data. For project updates and new migrations, use [Local workflows](../LOCAL_WORKFLOWS.md).

## Current Service Scope

This guide deploys PostgreSQL, Kafka, and Redis only. Add service-specific environment setup, Kubernetes resources, VS Code launch/debug instructions, and smoke tests when each custom service is implemented.
