# PostgreSQL Database

## Local Container

The root `compose.yaml` defines an optional local PostgreSQL container for fast service debugging. It uses a named volume and binds its host port to loopback only. It is not the Kubernetes deployment.

1. Copy `.env.example` to `.env` and replace the placeholder password.
2. Run the migration runner:

   ```powershell
   docker compose run --rm migrate
   ```

Compose starts PostgreSQL, waits for its health check, and applies the migrations packaged with the Helm chart. Re-running this command is safe: already recorded migrations are skipped.

The local database listens on the host port configured by `POSTGRES_HOST_PORT` (default `5432`). Do not commit `.env` or use development credentials in a shared or production environment.

## Migration Contract

- Each migration has a sequential four-digit ID, such as `0001`, and a descriptive filename.
- The `public.migrations` table records `id`, `description`, `applied_at`, and `applied_by`.
- The migration runner serializes concurrent runs with a PostgreSQL transaction-scoped advisory lock.
- A migration's schema changes and its history record are committed in the same transaction. If any statement fails, both changes and the history record roll back.
- Before applying a migration, the script checks whether its ID is already recorded. If it is, the migration is skipped.
- Never edit a migration that has already been applied to a shared database. Add a new numbered migration and append it to `deploy/helm/postgres/files/migrate.sql`.
- Migration history is append-only. A later schema change must not rewrite or delete an earlier history record.

`applied_by` defaults to PostgreSQL's `current_user`, so it records the database role used by the migration connection.

| Column | Type | Behavior |
|---|---|---|
| `id` | `text` | Primary key; four-digit migration identifier such as `0001`, preserving leading zeros |
| `description` | `text` | Required summary of the migration |
| `applied_at` | `timestamptz` | Required; defaults to the transaction timestamp |
| `applied_by` | `text` | Required; defaults to the PostgreSQL role that applied the migration |

## Migration 0001

`deploy/helm/postgres/files/migrations/0001_create_symbols.sql` creates the migration history table and the initial `public.symbols` table:

| Column | Type | Constraint |
|---|---|---|
| `open` | `numeric` | Required |
| `close` | `numeric` | Required |
| `min` | `numeric` | Required |
| `max` | `numeric` | Required |
| `symbol` | `text` | Required; no blank or surrounding whitespace |
| `opendate` | `bigint` | Required; Unix epoch minutes from `1970-01-01 00:00:00 UTC` |

The primary key is `(symbol, opendate)`, assuming one candle interval per symbol and opening timestamp. `opendate` is an integer count of minutes since the Unix epoch, not a timezone-dependent SQL timestamp. `min` must not exceed `max`, and both `open` and `close` must lie within that range. `numeric` avoids binary floating-point rounding in stored price values.

If the dataset needs multiple intervals for the same symbol and timestamp, add an explicit interval column in a later migration and update the key accordingly.

## Metronome Migrations

Migration `0002` creates `metronome.schedules` with validated schedule definitions and an update timestamp trigger. The schedule ID `keys` is reserved for the Redis list. Migration `0003` seeds the two schedules described in the [Metronome design](microservices/metronome.md). Both use the same transactional migration history and are skipped on subsequent runs.

Inside Kubernetes, services connect to the `postgres` ClusterIP Service on port `5432`. For local host-side debugging, use the port-forward command in [Local workflows](LOCAL_WORKFLOWS.md).

## Production Boundary

PostgreSQL is intentionally a single instance, not an HA cluster. The Kubernetes chart uses one StatefulSet replica and a persistent volume claim. Losing the node can make the database unavailable until it is recovered; multiple Kubernetes nodes are intended primarily for custom application services. Before production use, define persistent storage, a least-privilege runtime role separate from the migration role, backup/restore procedures, and a tested recovery process. Do not deploy the local Compose database as a production service.
