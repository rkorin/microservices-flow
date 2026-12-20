import json

import pytest

from metronome.core import Definition, DependencyError, Metronome, Schedule, sleep_seconds


class Repository:
    def __init__(self):
        self.rows = {
            "hyrs-v1": Definition("hyrs-v1", "hyperliquid.read_symbols", 30, 5400),
            "rpc-gas-v1": Definition("rpc-gas-v1", "rpc.gas", 120, 7200),
        }
        self.calls = []
        self.fail = False

    def all_enabled(self):
        self.calls.append("all")
        if self.fail:
            raise DependencyError("postgresql", "Unable to load schedules")
        return list(self.rows.values())

    def get_enabled(self, schedule_id):
        self.calls.append(schedule_id)
        if self.fail:
            raise DependencyError("postgresql", "Unable to load schedules")
        return self.rows.get(schedule_id)


class Cache:
    def __init__(self):
        self.list = []
        self.schedules = {}
        self.fail = False
        self.snapshot_count = 0

    def ping(self):
        if self.fail:
            raise DependencyError("redis", "Unable to access schedule cache")

    def keys(self):
        return list(self.list)

    def create_snapshot(self, definitions, now):
        self.snapshot_count += 1
        self.list = [d.key for d in definitions]
        for definition in definitions:
            self.schedules[definition.key] = Schedule(
                definition.key, definition.job_type, definition.interval_seconds,
                (now // definition.interval_seconds + 1) * definition.interval_seconds,
            )

    def get(self, key):
        return self.schedules.get(key)

    def restore(self, key, definition, now):
        if not self.list:
            return False
        if definition is None:
            self.list.remove(key)
        else:
            self.schedules[key] = Schedule(
                key, definition.job_type, definition.interval_seconds,
                (now // definition.interval_seconds + 1) * definition.interval_seconds,
            )
        return True

    def advance(self, key, next_fire_at):
        if key in self.schedules:
            previous = self.schedules[key]
            self.schedules[key] = Schedule(key, previous.job_type, previous.interval_seconds, next_fire_at)


class Publisher:
    def __init__(self):
        self.messages = []
        self.fail_topics = set()

    def send(self, topic, payload):
        if topic in self.fail_topics:
            raise DependencyError("kafka", "Unable to publish message")
        self.messages.append((topic, payload))


@pytest.fixture
def context():
    now = [1800000000]
    repo, cache, publisher = Repository(), Cache(), Publisher()
    return now, repo, cache, publisher, Metronome(repo, cache, publisher, lambda: now[0])


def test_initial_load_and_restart_reuses_cache(context):
    now, repo, cache, publisher, service = context
    assert service.check() == 31
    assert repo.calls == ["all"]
    assert {s.next_fire_at for s in cache.schedules.values()} == {1800000030, 1800000120}
    repo.fail = True
    for offset in range(5, 121, 5):
        now[0] = 1800000000 + offset
        service = Metronome(repo, cache, publisher, lambda: now[0])
        service.check()
    assert repo.calls == ["all"]
    assert cache.snapshot_count == 1
    assert [topic for topic, _ in publisher.messages].count("hyperliquid") == 4
    assert [topic for topic, _ in publisher.messages].count("rpc") == 1


@pytest.mark.parametrize(("distance", "expected"), [(1, 2), (30, 31), (36000, 120), (0, 1), (-10, 1)])
def test_sleep(distance, expected):
    assert sleep_seconds([Schedule("k", "a.b", 30, 100 + distance)], 100) == expected


def test_empty_sleep():
    assert sleep_seconds([], 100) == 120


def test_due_messages_and_overdue_advance(context):
    now, _, cache, publisher, service = context
    service.check()
    cache.schedules = {
        "metronome:hyrs-v1": Schedule("metronome:hyrs-v1", "hyperliquid.read_symbols", 30, now[0] - 90),
        "metronome:rpc-gas-v1": Schedule("metronome:rpc-gas-v1", "rpc.gas", 120, now[0]),
    }
    service.check()
    assert publisher.messages == [
        ("hyperliquid", {"job_type": "hyperliquid.read_symbols", "scheduled_at_epoch_seconds": now[0] - 90}),
        ("rpc", {"job_type": "rpc.gas", "scheduled_at_epoch_seconds": now[0]}),
    ]
    assert cache.schedules["metronome:hyrs-v1"].next_fire_at == now[0] + 30
    assert cache.schedules["metronome:rpc-gas-v1"].next_fire_at == now[0] + 120


def test_missing_hash_restore_or_remove_and_ignore_old_key(context):
    _, repo, cache, publisher, service = context
    service.check()
    del cache.schedules["metronome:hyrs-v1"]
    service.check()
    assert repo.calls == ["all", "hyrs-v1"]
    del repo.rows["hyrs-v1"]
    del cache.schedules["metronome:hyrs-v1"]
    service.check()
    assert cache.list == ["metronome:rpc-gas-v1"]
    cache.schedules["metronome:old"] = Schedule("metronome:old", "old.job", 1, 0)
    service.check()
    assert publisher.messages == []


def test_missing_list_reloads_new_schedules_and_ignores_old_hash(context):
    _, repo, cache, publisher, service = context
    service.check()
    cache.list.clear()
    del repo.rows["hyrs-v1"]
    repo.rows["new"] = Definition("new", "new.job", 60, 100)
    cache.schedules["metronome:hyrs-v1"] = Schedule(
        "metronome:hyrs-v1", "hyperliquid.read_symbols", 30, 0)
    service.check()
    assert repo.calls == ["all", "all"]
    assert set(cache.list) == {"metronome:rpc-gas-v1", "metronome:new"}
    assert cache.schedules["metronome:hyrs-v1"].next_fire_at == 0
    assert publisher.messages == []


def test_kafka_failure_retries_without_advancing(context):
    now, _, cache, publisher, service = context
    service.check()
    now[0] += 30
    publisher.fail_topics.add("hyperliquid")
    assert service.check() == 1
    assert not service.ready
    assert cache.schedules["metronome:hyrs-v1"].next_fire_at == now[0]
    assert publisher.messages[-1][0] == "metronome.errors"
    publisher.fail_topics.clear()
    service.check()
    assert publisher.messages[-1][0] == "hyperliquid"
    assert service.ready
    assert service.consecutive_errors == 0


def test_fifth_error_and_failed_error_publication(context, caplog):
    _, repo, _, publisher, service = context
    repo.fail = True
    publisher.fail_topics.add("metronome.errors")
    assert [service.check() for _ in range(5)] == [120, 120, 120, 120, 3600]
    assert service.consecutive_errors == 0
    events = [json.loads(record.message) for record in caplog.records]
    assert len([event for event in events if event["event"] == "error_publication_failed"]) == 5
    assert [event["consecutive_errors"] for event in events if event["event"] == "service_error"] == [1, 2, 3, 4, 5]


def test_error_free_iteration_resets_counter_and_redis_outage(context):
    _, _, cache, publisher, service = context
    cache.fail = True
    for _ in range(4):
        assert service.check() == 120
    assert service.consecutive_errors == 4
    assert not service.ready
    assert all(topic == "metronome.errors" for topic, _ in publisher.messages)
    cache.fail = False
    service.check()
    assert service.ready
    assert service.consecutive_errors == 0


def test_shutdown_does_not_start_another_publication(context):
    now, repo, cache, publisher, service = context
    service.check()
    now[0] += 30
    stopping = Metronome(repo, cache, publisher, lambda: now[0], lambda: True)
    assert stopping.check() == 0
    assert publisher.messages == []
