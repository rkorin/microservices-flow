import json
import os
import time
from collections.abc import Mapping

import psycopg
import redis
from confluent_kafka import KafkaException, Producer
from psycopg.rows import dict_row

from .core import Definition, DependencyError, Schedule, boundary

KEYS = "metronome:keys"

SNAPSHOT = """
if redis.call('exists', KEYS[1]) == 1 then return 0 end
local rows = cjson.decode(ARGV[1])
local max_ttl = 0
for _, row in ipairs(rows) do
    redis.call('del', row.key)
    redis.call('hset', row.key, 'job_type', row.job_type,
        'interval_seconds', row.interval_seconds, 'next_fire_at', row.next_fire_at)
    redis.call('expire', row.key, row.ttl)
    redis.call('rpush', KEYS[1], row.key)
    max_ttl = math.max(max_ttl, row.ttl)
end
redis.call('expire', KEYS[1], max_ttl)
return 1
"""

RESTORE = """
if redis.call('exists', KEYS[1]) == 0 then return 0 end
if ARGV[1] == '' then
    redis.call('lrem', KEYS[1], 0, KEYS[2])
    return 1
end
if redis.call('exists', KEYS[2]) == 0 then
    redis.call('hset', KEYS[2], 'job_type', ARGV[1],
        'interval_seconds', ARGV[2], 'next_fire_at', ARGV[3])
    redis.call('expire', KEYS[2], ARGV[4])
end
return 1
"""

ADVANCE = """
if redis.call('exists', KEYS[1]) == 1 then
    redis.call('hset', KEYS[1], 'next_fire_at', ARGV[1])
end
"""


class PostgresRepository:
    def __init__(self, settings: Mapping[str, str]):
        self.settings = settings

    def _query(self, query: str, params: tuple[str, ...] = ()) -> list[Definition]:
        try:
            with psycopg.connect(
                host=self.settings["PGHOST"], port=self.settings["PGPORT"],
                dbname=self.settings["PGDATABASE"], user=self.settings["PGUSER"],
                password=self.settings["PGPASSWORD"], connect_timeout=5,
                options="-c statement_timeout=5000", row_factory=dict_row,
            ) as connection:
                with connection.cursor() as cursor:
                    cursor.execute(query, params)
                    return [Definition(**row) for row in cursor.fetchall()]
        except psycopg.Error as error:
            raise DependencyError("postgresql", "Unable to load schedules") from error

    def all_enabled(self) -> list[Definition]:
        return self._query(
            "SELECT schedule_id, job_type, interval_seconds, cache_ttl_seconds "
            "FROM metronome.schedules WHERE enabled ORDER BY schedule_id"
        )

    def get_enabled(self, schedule_id: str) -> Definition | None:
        rows = self._query(
            "SELECT schedule_id, job_type, interval_seconds, cache_ttl_seconds "
            "FROM metronome.schedules WHERE enabled AND schedule_id = %s", (schedule_id,)
        )
        return rows[0] if rows else None


class RedisCache:
    def __init__(self, host: str, port: int):
        self.client = redis.Redis(host=host, port=port, decode_responses=True,
                                  socket_connect_timeout=5, socket_timeout=5)

    def _call(self, func, *args, **kwargs):
        try:
            return func(*args, **kwargs)
        except redis.RedisError as error:
            raise DependencyError("redis", "Unable to access schedule cache") from error

    def ping(self) -> None:
        self._call(self.client.ping)

    def keys(self) -> list[str]:
        return self._call(self.client.lrange, KEYS, 0, -1)

    def create_snapshot(self, definitions: list[Definition], now: int) -> None:
        rows = [{"key": d.key, "job_type": d.job_type, "interval_seconds": d.interval_seconds,
                 "next_fire_at": boundary(now, d.interval_seconds), "ttl": d.cache_ttl_seconds}
                for d in definitions]
        self._call(self.client.eval, SNAPSHOT, 1, KEYS, json.dumps(rows))

    def get(self, key: str) -> Schedule | None:
        data = self._call(self.client.hgetall, key)
        if not data:
            return None
        try:
            schedule = Schedule(key, data["job_type"], int(data["interval_seconds"]),
                                int(data["next_fire_at"]))
            if schedule.interval_seconds <= 0 or not schedule.job_type.strip():
                raise ValueError("Invalid cached schedule")
            return schedule
        except (KeyError, ValueError, TypeError) as error:
            raise DependencyError("redis", "Invalid cached schedule") from error

    def restore(self, key: str, definition: Definition | None, now: int) -> bool:
        args = ("", 0, 0, 0) if definition is None else (
            definition.job_type, definition.interval_seconds,
            boundary(now, definition.interval_seconds), definition.cache_ttl_seconds)
        return bool(self._call(self.client.eval, RESTORE, 2, KEYS, key, *args))

    def advance(self, key: str, next_fire_at: int) -> None:
        self._call(self.client.eval, ADVANCE, 1, key, next_fire_at)

    def close(self) -> None:
        self.client.close()


class KafkaPublisher:
    def __init__(self, bootstrap_servers: str):
        self.producer = Producer({"bootstrap.servers": bootstrap_servers, "acks": "all",
                                  "message.timeout.ms": 5000,
                                  "socket.timeout.ms": 3000})

    def send(self, topic: str, payload: dict[str, object]) -> None:
        result: list[object] = []

        def delivered(error, message):
            result.append(error)

        try:
            self.producer.produce(topic, json.dumps(payload, separators=(",", ":")).encode(),
                                  on_delivery=delivered)
            deadline = time.monotonic() + 6
            while not result and time.monotonic() < deadline:
                self.producer.poll(min(0.2, max(0, deadline - time.monotonic())))
        except (KafkaException, BufferError) as error:
            raise DependencyError("kafka", "Unable to publish message") from error
        if not result or result[0] is not None:
            raise DependencyError("kafka", "Unable to publish message")

    def close(self) -> None:
        self.producer.flush(5)


def settings_from_environment() -> dict[str, str]:
    required = ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD",
                "REDIS_HOST", "REDIS_PORT", "KAFKA_BOOTSTRAP_SERVERS")
    settings = {key: os.environ.get(key, "") for key in required}
    missing = [key for key, value in settings.items() if not value]
    if missing:
        raise ValueError("Missing required settings: " + ", ".join(missing))
    for key in ("PGPORT", "REDIS_PORT"):
        try:
            port = int(settings[key])
        except ValueError as error:
            raise ValueError(f"{key} must be a valid port") from error
        if not 1 <= port <= 65535:
            raise ValueError(f"{key} must be a valid port")
    return settings
