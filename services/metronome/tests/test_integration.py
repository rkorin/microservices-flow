import json
import os
import time
import uuid

import psycopg
import pytest
from confluent_kafka import Consumer

from metronome.adapters import KafkaPublisher, PostgresRepository, RedisCache
from metronome.core import Definition, DependencyError, Metronome

pytestmark = pytest.mark.skipif(
    os.environ.get("METRONOME_INTEGRATION") != "1",
    reason="Requires an isolated, migrated PostgreSQL/Redis/Kafka stack",
)


@pytest.fixture
def dependencies():
    settings = {name: os.environ[name] for name in
                ("PGHOST", "PGPORT", "PGDATABASE", "PGUSER", "PGPASSWORD")}
    repository = PostgresRepository(settings)
    cache = RedisCache(os.environ["REDIS_HOST"], int(os.environ["REDIS_PORT"]))
    publisher = KafkaPublisher(os.environ["KAFKA_BOOTSTRAP_SERVERS"])
    keys = ["metronome:keys", "metronome:hyrs-v1", "metronome:rpc-gas-v1", "metronome:old-test"]
    cache.client.delete(*keys)
    yield repository, cache, publisher, settings
    cache.client.delete(*keys)
    cache.close()
    publisher.close()


def test_migrations_and_real_cache_ttls(dependencies):
    repo, cache, _, settings = dependencies
    definitions = repo.all_enabled()
    assert [(row.schedule_id, row.job_type, row.interval_seconds, row.cache_ttl_seconds)
            for row in definitions] == [
        ("hyrs-v1", "hyperliquid.read_symbols", 30, 7200),
        ("rpc-gas-v1", "rpc.gas", 120, 7200),
    ]
    with psycopg.connect(host=settings["PGHOST"], port=settings["PGPORT"],
                         dbname=settings["PGDATABASE"], user=settings["PGUSER"],
                         password=settings["PGPASSWORD"]) as conn:
        assert conn.execute("SELECT id FROM public.migrations WHERE id IN ('0002', '0003') ORDER BY id").fetchall() == [
            ("0002",), ("0003",)]

    custom = [Definition("hyrs-v1", "hyperliquid.read_symbols", 30, 5400),
              Definition("rpc-gas-v1", "rpc.gas", 120, 7200)]
    cache.create_snapshot(custom, 1800000000)
    assert cache.keys() == ["metronome:hyrs-v1", "metronome:rpc-gas-v1"]
    assert 5398 <= cache.client.ttl("metronome:hyrs-v1") <= 5400
    assert 7198 <= cache.client.ttl("metronome:keys") <= 7200
    cache.client.expire("metronome:keys", 300)
    cache.client.expire("metronome:rpc-gas-v1", 250)
    cache.advance("metronome:rpc-gas-v1", 1800000120)
    assert 248 <= cache.client.ttl("metronome:rpc-gas-v1") <= 250
    cache.client.delete("metronome:hyrs-v1")
    assert cache.restore("metronome:hyrs-v1", custom[0], 1800000000)
    assert 298 <= cache.client.ttl("metronome:keys") <= 300
    assert 5398 <= cache.client.ttl("metronome:hyrs-v1") <= 5400
    assert cache.restore("metronome:hyrs-v1", None, 1800000000)
    assert cache.keys() == ["metronome:rpc-gas-v1"]
    assert 298 <= cache.client.ttl("metronome:keys") <= 300
    cache.client.delete("metronome:keys")
    assert not cache.restore("metronome:hyrs-v1", custom[0], 1800000000)
    cache.client.delete("metronome:hyrs-v1")
    cache.advance("metronome:hyrs-v1", 1800000030)
    assert not cache.client.exists("metronome:hyrs-v1")


def test_real_kafka_messages_and_old_cache_key(dependencies):
    repo, cache, publisher, _ = dependencies
    consumer = Consumer({
        "bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
        "group.id": "metronome-test-" + uuid.uuid4().hex,
        "auto.offset.reset": "latest",
        "enable.auto.commit": False,
    })
    consumer.subscribe(["hyperliquid", "rpc", "metronome.errors"])
    # Ensure assignment is complete before publishing.
    deadline = time.monotonic() + 20
    while not consumer.assignment() and time.monotonic() < deadline:
        consumer.poll(0.5)
    assert consumer.assignment()

    now = 1800000000
    service = Metronome(repo, cache, publisher, lambda: now)
    service.check()
    cache.client.hset("metronome:hyrs-v1", "next_fire_at", now)
    cache.client.hset("metronome:rpc-gas-v1", "next_fire_at", now)
    cache.client.hset("metronome:old-test", mapping={
        "job_type": "old.job", "interval_seconds": "1", "next_fire_at": "0"})
    cache.client.expire("metronome:old-test", 60)
    service.check()
    service.report_error(DependencyError("postgresql", "Unable to load schedules"))
    received = {}
    deadline = time.monotonic() + 20
    while len(received) < 3 and time.monotonic() < deadline:
        message = consumer.poll(0.5)
        if message is not None and not message.error():
            received[message.topic()] = json.loads(message.value())
    consumer.close()
    assert received == {
        "hyperliquid": {"job_type": "hyperliquid.read_symbols", "scheduled_at_epoch_seconds": now},
        "rpc": {"job_type": "rpc.gas", "scheduled_at_epoch_seconds": now},
        "metronome.errors": {
            "service": "metronome", "error_type": "postgresql",
            "message": "Unable to load schedules", "occurred_at_epoch_seconds": now,
            "consecutive_errors": 1,
        },
    }
    assert cache.get("metronome:hyrs-v1").next_fire_at == now + 30
    assert cache.get("metronome:rpc-gas-v1").next_fire_at == now + 120
    assert cache.client.exists("metronome:old-test")
