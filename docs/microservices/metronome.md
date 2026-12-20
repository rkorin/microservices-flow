# Metronome: Milestone 1

**Status:** The service, migrations, tests, Compose configuration, and Helm chart are implemented. The Kubernetes deployment and production readiness require validation in the target environment.

## 1. Purpose

Metronome sends scheduled job signals to Kafka; it does not execute the jobs. PostgreSQL stores the schedule definitions, and Redis holds their working copies and next-run times. Metronome repeatedly checks Redis, publishes due signals, and normally sleeps until the next job, at most two minutes; after five consecutive errors it sleeps for one hour. Redis entries expire according to their configured TTL and are restored from PostgreSQL; if Redis is unavailable, Metronome stops publishing job signals. Restarting or updating Metronome does not reset existing Redis entries.

## 2. Data

### PostgreSQL: schedule definitions

Table `metronome.schedules`:

| Column | Type | Meaning |
|---|---|---|
| `schedule_id` | `text` | Primary key, used to identify the schedule in Redis |
| `job_type` | `text` | Required, unique, nonempty job name; the part before `.` names the Kafka topic |
| `enabled` | `boolean` | Required; defaults to `true` |
| `interval_seconds` | `integer` | Required positive interval between scheduled times |
| `cache_ttl_seconds` | `integer` | Required positive Redis cache lifetime; defaults to 7200 seconds |
| `created_at` | `timestamptz` | Required; defaults to transaction time |
| `updated_at` | `timestamptz` | Required; defaults to transaction time and is updated when the configuration changes |

Initial rows:

| `schedule_id` | `job_type` | `enabled` | `interval_seconds` | `cache_ttl_seconds` |
|---|---|---|---:|---:|
| `hyrs-v1` | `hyperliquid.read_symbols` | `true` | 30 | 7200 |
| `rpc-gas-v1` | `rpc.gas` | `true` | 120 | 7200 |

### Redis: working schedules

`metronome:keys` is a Redis list containing the full keys of the enabled schedules:

```text
metronome:hyrs-v1
metronome:rpc-gas-v1
```

Each listed key is a Redis hash with its own TTL from PostgreSQL:

| Redis key | `job_type` | `interval_seconds` | Example `next_fire_at` |
|---|---|---:|---:|
| `metronome:hyrs-v1` | `hyperliquid.read_symbols` | 30 | 1800000000 |
| `metronome:rpc-gas-v1` | `rpc.gas` | 120 | 1800000000 |

`next_fire_at` is an integer Unix timestamp in seconds. When the list is created, `metronome:keys` gets the maximum `cache_ttl_seconds` of all loaded schedules. Restoring an individual hash does not change the list's expiration, and updating `next_fire_at` does not extend either TTL. The list is the source of schedule keys; the service does not discover schedules with `SCAN`.

If the list expires and the new PostgreSQL snapshot contains only schedule A, the new list contains only A. An old Redis hash for B can remain until its own TTL expires, but Metronome does not read or process B because it is not in the list. This also applies if B's TTL was previously extended.

### Kafka: job signals

Metronome derives the topic from the part of `job_type` before the first dot. The JSON value has **exactly two fields**: `job_type` and `scheduled_at_epoch_seconds`. The timestamp is the scheduled Unix time, not the interval; neither `schedule_id` nor `interval_seconds` is sent.

Topic `hyperliquid`:

```json
{"job_type":"hyperliquid.read_symbols","scheduled_at_epoch_seconds":1800000000}
```

Topic `rpc`:

```json
{"job_type":"rpc.gas","scheduled_at_epoch_seconds":1800000000}
```

These are two separate messages. Metronome does not read prices or call Ethereum RPC.

### Kafka: service errors

Publish Metronome errors to the separate topic `metronome.errors`. For example:

```json
{
  "service": "metronome",
  "error_type": "postgresql",
  "message": "Unable to load schedules",
  "occurred_at_epoch_seconds": 1800000000,
  "consecutive_errors": 1
}
```

`error_type` identifies the failing dependency or operation; `message` is a sanitized description without credentials or connection secrets. These error messages are separate from the two-field job signals.

## 3. Implementation Steps

### 3.1. Create the schedule table

1. Add `deploy/helm/postgres/files/migrations/0002_create_metronome_schedules.sql`. Create the `metronome` schema and the table described in section 2. Enforce a primary key on `schedule_id`, a unique nonempty `job_type`, and positive `interval_seconds` and `cache_ttl_seconds`.
2. Add `deploy/helm/postgres/files/migrations/0003_seed_initial_schedules.sql` to insert the two rows from section 2.
3. Append both migrations to `deploy/helm/postgres/files/migrate.sql`. Add both migration files to the PostgreSQL Helm migration ConfigMap and Job volume mappings.
4. Run the existing migration runner twice. Confirm both rows exist and the second run does not insert duplicates.

### 3.2. Create Kafka topics

1. Configure the `hyperliquid`, `rpc`, and `metronome.errors` topics.
2. Validate that Metronome can publish the job signals and service errors from section 2. No market-data service or RPC reader is needed for this milestone.

### 3.3. Implement Metronome

The `services/metronome/` Python service has its own package, entry point, and tests. Run one instance. The following pseudocode describes its intended behavior:

```text
consecutive_errors = 0

function report_error(error):
    consecutive_errors += 1
    log the error locally
    try to publish the error and consecutive_errors to metronome.errors
    if publishing the error fails:
        log that failure locally without calling report_error again

    if consecutive_errors >= 5:
        consecutive_errors = 0
        sleep 1 hour
        return "pause"

    return "continue"

while not stopping:
    errors_this_iteration = 0

    if Redis is unavailable:
        report not-ready
        if report_error(Redis error) != "pause":
            sleep up to 120 seconds
        continue

    schedule_keys = read metronome:keys from Redis
    if metronome:keys does not exist:
        try to load enabled schedules from PostgreSQL
        if load succeeds:
            if there are enabled schedules:
                create each schedule hash using its cache_ttl_seconds
                create metronome:keys with TTL = maximum cache_ttl_seconds
                schedule_keys = the created schedule keys
            else:
                schedule_keys = empty
        else:
            if report_error(PostgreSQL error) != "pause":
                sleep up to 120 seconds
            continue

    schedules = empty
    for each schedule_key in schedule_keys:
        schedule = read schedule_key from Redis
        if schedule_key does not exist:
            read that schedule from PostgreSQL
            if the read failed:
                if report_error(PostgreSQL error) != "pause":
                    sleep up to 120 seconds
                continue the outer while loop
            if the schedule is disabled or deleted:
                remove schedule_key from metronome:keys
                continue
            create schedule_key using its cache_ttl_seconds

        add schedule to schedules
        if schedule.next_fire_at <= current time:
            publish {
                job_type: schedule.job_type,
                scheduled_at_epoch_seconds: schedule.next_fire_at
            } to the topic before the first "." in job_type

            if Kafka confirmed the message:
                set schedule.next_fire_at to the first future interval boundary
                update that Redis hash without changing its TTL
            else:
                if report_error(Kafka error) == "pause":
                    continue the outer while loop

    if errors_this_iteration == 0:
        consecutive_errors = 0

    next_fire_at = minimum next_fire_at of the working schedules
    if there are no working schedules:
        sleep_seconds = 120
    else:
        seconds_until_next = max(0, next_fire_at - current time)
        sleep_seconds = min(seconds_until_next + 1, 120)

    sleep sleep_seconds

close connections
```

`report_error` also increments `errors_this_iteration`. The counter is shared across Redis, PostgreSQL, Kafka, and other reported service errors. A complete loop iteration with no errors resets the consecutive-error counter; successful operations inside an iteration that already reported an error do not reset it. On the fifth consecutive error, Metronome reports that error, resets the counter, and immediately sleeps for one hour without checking schedules during that sleep. After the hour it resumes the loop; a restart during the wait cancels the wait and resets the in-memory counter.

Publishing to `metronome.errors` is attempted with a bounded timeout. If Kafka is unavailable, the original error and the failed error-publication attempt are written to the local structured log; the latter does not call `report_error` recursively or increment the counter again. A failure to report to Kafka must not be presented as a successful publication.

The first check happens immediately after each process start. Read `metronome:keys`; do not overwrite valid hashes or their TTLs when restarting. If the list is missing, load all enabled rows from PostgreSQL and create the list and schedule hashes together; each hash receives its own TTL and the list receives their maximum TTL. For each row loaded from PostgreSQL, calculate its first future boundary as `((current_epoch_seconds // interval_seconds) + 1) * interval_seconds`.

If a listed hash is missing, reload only that row from PostgreSQL and give the restored hash its configured TTL. Do not change the list's expiration; if the list has expired during restoration, reload all schedules instead. When a row is disabled or deleted, remove its key from the list without changing the list's expiration. If the list becomes empty, delete it. If PostgreSQL has no enabled rows, do not create an empty list; retry on the next loop.

After each check, calculate the sleep using the **current** time and the earliest next-run time among the working schedules:

| Time until the next run | Sleep |
|---:|---:|
| 1 second | 2 seconds |
| 30 seconds | 31 seconds |
| 10 hours | 120 seconds |
| Already due, for example after a failed Kafka send | 1 second |
| No working schedules | 120 seconds |

The sleep must be interruptible on shutdown. A new or changed Redis schedule that appears while the process sleeps is noticed on a later check. Normal scheduling sleep is at most 120 seconds; the one-hour error pause is an explicit exception.

For each due schedule, publish one message using the two fields in section 2. After Kafka confirms it, update only that hash's `next_fire_at` without extending its TTL; if the hash expired during publication, do not create a partial hash. If a Kafka send fails, log and count the error, leave its `next_fire_at` unchanged, and retry on a later check. If PostgreSQL is unavailable, continue with existing Redis hashes; when a required hash or the list is missing, report the error and retry loading. If Redis is unavailable, publish no job signals, report not-ready and the error, and retry the connection. When Redis returns, use its existing list and hashes; if the list is missing, load all schedules from PostgreSQL.

For example, if the current time is `1800000000` and both hashes have `next_fire_at=1800000000`, Metronome sends the two messages in section 2. Once Kafka confirms each send, it sets the Hyperliquid hash's `next_fire_at` to `1800000030` and the RPC hash's to `1800000120`.

If several intervals have elapsed, Metronome sends one signal for the stored due time and advances directly to the first future boundary; it does not emit a backlog of every missed interval. Kafka publication and Redis update are separate operations: a failure between them can cause a duplicate on retry.

Changes to an existing PostgreSQL row are picked up when its hash is restored; new rows are discovered on a full load after `metronome:keys` expires or is cleared. For example, if schedule A has a five-minute TTL and the list has a 20-minute TTL, A is restored as it expires, but the list still expires 20 minutes after it was created. Metronome then reloads all enabled schedules on the next check.

## 4. Testing

Use unit tests with a controlled clock, plus integration tests with PostgreSQL, Redis, Kafka, and a test-only Kafka reader. No domain consumer is required.

| Test | Steps | Expected result |
|---|---|---|
| Migration | Run migrations twice and query the table. | Exactly the two rows in section 2; no duplicates. |
| Empty Redis | Start with no `metronome:keys` and time `1800000000`. | Load PostgreSQL once; create both hashes and the list with TTLs of 7200 seconds and next times `1800000030` and `1800000120`. |
| Existing Redis | Start with a valid list and both hashes; PostgreSQL is unavailable. | Read Redis without changing the list, hashes, timestamps, or TTLs; no PostgreSQL schedule query. |
| Restart every five seconds | Restart Metronome every five seconds for 120 seconds while Redis remains intact; allow the first check after each start. | Startup never resets hashes or TTLs. With no interruption during publication, Hyperliquid sends its four due signals and RPC sends its one due signal. |
| Sleep calculation | After a check, set the nearest next run to 1 second, 30 seconds, then 10 hours away. | The loop sleeps 2 seconds, 31 seconds, then 120 seconds, respectively. |
| Due or empty sleep | After a check, leave a failed job overdue; separately test no working schedules. | The loop sleeps 1 second for the overdue job and 120 seconds when there are no working schedules. |
| Not due | Set both next times in the future; run one check. | No Kafka messages; hashes unchanged. |
| Hyperliquid due | Set only Hyperliquid due at `1800000030`; run a check at that time. | One message on `hyperliquid` with timestamp `1800000030`; its next time is `1800000060`; no RPC message. |
| Both due | Set both hashes due at `1800000000`; run a check at that time. | One exact two-field message on each topic; next times become `1800000030` and `1800000120`. |
| Different TTLs | Load schedules with TTLs of 5400 and 7200 seconds. | Each hash receives its configured TTL; `metronome:keys` receives 7200 seconds. Normal `next_fire_at` updates do not extend them. |
| Restore without extending list | At 5400 seconds, restore the expired 5400-second hash while the 7200-second hash remains. | Read only the missing row from PostgreSQL; the restored hash expires at 10800 seconds, while the list still expires at 7200 seconds. The other hash is unchanged. |
| Disabled or deleted schedule | A listed hash is missing and its PostgreSQL row is disabled or deleted. | Remove that key from the list without changing the list's expiration. If no keys remain, delete the list. |
| Missing schedule key | Delete one listed hash and run a check. | Restore that schedule only; preserve the other hash and the list's expiration. |
| Missing list | Delete `metronome:keys` and run a check. | Reload all enabled schedules from PostgreSQL and recreate the list and hashes with configured TTLs. |
| Old key outside the list | Expire the list; keep an old hash B; reload PostgreSQL with only A enabled. | The new list contains only A. Metronome does not read, publish for, or delete B; B expires according to its own TTL. |
| Redis outage | Make Redis unavailable, then restore it. | No new messages while Redis is unavailable; an error is visible; intact hashes are reused after recovery. |
| PostgreSQL outage | Make PostgreSQL unavailable with no cached hashes. | Each failed load emits an error and waits up to 120 seconds before retrying; the fifth consecutive error starts the one-hour pause instead. |
| Error counter | Produce four reported errors in consecutive iterations, then complete a full iteration without errors. | Each error is counted and reported to `metronome.errors`; the successful iteration resets the counter. |
| Fifth error | Produce five reported errors without an error-free iteration. | The fifth error reports count 5; reset the counter to 0 and sleep one hour without checking or publishing jobs. |
| Pause reset on restart | Restart Metronome during the one-hour error pause. | The wait is cancelled and the counter starts at 0; existing Redis schedules are not reset. |
| Kafka unavailable for errors | Cause an error while Kafka is unavailable. | Log the original error and failed error publication locally; no recursive error reports or additional counter increment. |
| Kafka outage | Fail a publish attempt, then restore Kafka. | Failure is visible; the affected `next_fire_at` is not advanced; a later check retries it. |
| Overdue job | Set `next_fire_at` several intervals in the past. | One message is sent for the stored due time; the next time moves to the first future boundary, without a backlog. |

Integration tests must also inspect the actual Kafka JSON values and Redis TTLs. For a real-clock smoke test, observe at least 125 seconds with healthy dependencies: Hyperliquid is scheduled every 30 seconds and gas every 120 seconds. Check the scheduled timestamps in messages; the extra second in the sleep calculation means publication can happen after the scheduled boundary.

## 5. Deployment Steps

1. Add a Dockerfile for `services/metronome/`, using the project's established Python runtime and dependency rules.
2. Add Metronome to `compose.yaml` with PostgreSQL, Redis, and Kafka connection settings. Do not add domain consumer services as dependencies.
3. Add `deploy/helm/metronome/` with one replica, a `Recreate` deployment strategy, resource requests and limits, and health probes. Configure connection settings and obtain credentials through Kubernetes secrets.
4. Apply the PostgreSQL migrations and create the `hyperliquid`, `rpc`, and `metronome.errors` Kafka topics before starting Metronome. Deploy the chart to the cluster; connect it to the existing GitOps flow when Argo CD is configured.
5. Verify the pod becomes ready, `metronome:keys` and both schedule hashes exist, and a test reader observes messages on both topics. Restart the pod and verify that the existing Redis keys are not reset.

Milestone 1 is complete when these deployment checks and the tests in section 4 pass.

## 6. Notes

A future UI configurator can update schedules in PostgreSQL. To force a refresh, it can delete `metronome:keys` from Redis. The UI is not part of this milestone.
