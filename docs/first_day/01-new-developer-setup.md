# First Day: Docker Compose Setup

Use this guide to start Metronome, PostgreSQL, Kafka, and Redis with Docker Compose. It does not require a local Kubernetes cluster or host Python.

## 1. Clone and Inspect the Repository

Replace the placeholder with the repository URL provided by the team:

```powershell
git clone <company-repository-url>
Set-Location <repository-directory>
code .
```

Before changing files, read `AGENTS.md`, `docs/README.md`, `docs/DATABASE.md`, and `docs/LOCAL_WORKFLOWS.md`.

Install Git and Docker Desktop with Docker Compose, and start Docker Desktop. For host-side Metronome development, read the ignored `AGENTS.custom.md` and use only its recorded project Python invocation. If it is missing or fails, resolve the local setup rather than guessing another interpreter.

## 2. Create Local Configuration

If `.env` does not already exist, copy the example file and replace the placeholder password with a local-only value. Do not overwrite an existing `.env`.

PowerShell:

```powershell
Copy-Item .env.example .env
```

macOS/Linux:

```sh
cp .env.example .env
```

Do not commit `.env`, paste its contents into an issue, or reuse a production password. The checked-in `.env.example` contains placeholders, not credentials.

To inspect PostgreSQL in a GUI, use DBeaver Community or the company's standard PostgreSQL client.

## 3. Start the System

From the repository root, build and start Metronome and its prerequisites:

```powershell
docker compose up -d --build metronome
```

Compose starts PostgreSQL, Kafka, and Redis, applies pending database migrations, and creates the `hyperliquid`, `rpc`, and `metronome.errors` Kafka topics before starting Metronome. The migrations are safe to run again. Metronome publishes signals; it does not run market-data or RPC jobs.

```powershell
docker compose ps --all
```

PostgreSQL, Kafka, and Redis should be healthy and Metronome should be running. The one-off `migrate` and `kafka-topics` services should show exit code `0`; they are not expected to stay running.

## 4. Verify Metronome

Check readiness from inside the Metronome container:

```powershell
docker compose exec metronome python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/ready').status)"
```

The expected result is `200`. If the service is still starting or a required dependency is unavailable, wait briefly and retry; inspect the logs if it does not become ready.

Check the cached schedule list:

```powershell
docker compose exec redis redis-cli LRANGE metronome:keys 0 -1
```

For a fresh database, expect `metronome:hyrs-v1` and `metronome:rpc-gas-v1`. To observe new Hyperliquid signals, run:

```powershell
docker compose exec kafka /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server localhost:19092 --topic hyperliquid
```

Wait for a message with `job_type` equal to `hyperliquid.read_symbols` and a `scheduled_at_epoch_seconds` timestamp; the schedule interval is 30 seconds. Press `Ctrl+C` to stop the reader. The `rpc` topic receives `rpc.gas` signals every 120 seconds.

## 5. Inspect PostgreSQL

In DBeaver, connect using:

- **Host:** `127.0.0.1`
- **Port:** `POSTGRES_HOST_PORT` from `.env` (default `5432`)
- **Database:** `POSTGRES_DB` from `.env` (default `microservices_flow`)
- **Username:** `POSTGRES_USER` from `.env` (default `microservices_flow`)
- **Password:** `POSTGRES_PASSWORD` from `.env`

In `Schemas > public > Tables`, inspect `migrations`: a fresh database should contain IDs `0001`, `0002`, and `0003`. The `public.symbols` table is initially empty. Under the `metronome` schema, `schedules` contains the two initial schedules.

Host-side Kafka clients use `localhost:KAFKA_HOST_PORT` (default `9092`), and Redis clients use `localhost:REDIS_HOST_PORT` (default `6379`). Containers on the Compose network use `kafka:19092` and `redis:6379`. Redis is an unauthenticated, ephemeral local cache; do not expose it outside the workstation.

## 6. Troubleshooting

If a service does not become healthy or a one-off service fails, inspect its logs:

```powershell
docker compose ps --all
docker compose logs migrate kafka-topics metronome
docker compose logs postgres
docker compose logs kafka redis
```

Confirm DBeaver uses the host, port, database, username, and password from `.env`. If ports `5432`, `9092`, or `6379` are already in use, set unused values for `POSTGRES_HOST_PORT`, `KAFKA_HOST_PORT`, or `REDIS_HOST_PORT` in `.env` before starting the dependencies.

## 7. Stop the System

```powershell
docker compose down
```

This stops and removes this Compose project's containers but preserves PostgreSQL's named volume. Kafka's local broker data and Redis cache are temporary and are not preserved. To start everything again, repeat `docker compose up -d --build metronome`.

## Dependency-Only Mode

To run only PostgreSQL, Kafka, and Redis, use the dependency-only instructions in [Local workflows](../LOCAL_WORKFLOWS.md). That mode does not start Metronome or create its Kafka topics.
