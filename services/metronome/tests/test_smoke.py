import json
import os
import time
import uuid

import pytest
from confluent_kafka import Consumer


@pytest.mark.skipif(os.environ.get("METRONOME_SMOKE") != "1",
                    reason="Requires a running Metronome and isolated Kafka")
def test_real_clock_signals_for_125_seconds():
    consumer = Consumer({
        "bootstrap.servers": os.environ["KAFKA_BOOTSTRAP_SERVERS"],
        "group.id": "metronome-smoke-" + uuid.uuid4().hex,
        "auto.offset.reset": "latest",
        "enable.auto.commit": False,
    })
    consumer.subscribe(["hyperliquid", "rpc"])
    deadline = time.monotonic() + 20
    while not consumer.assignment() and time.monotonic() < deadline:
        consumer.poll(0.5)
    assert consumer.assignment()

    messages = {"hyperliquid": [], "rpc": []}
    deadline = time.monotonic() + 125
    try:
        while time.monotonic() < deadline:
            message = consumer.poll(min(0.5, max(0, deadline - time.monotonic())))
            if message is not None and not message.error():
                messages[message.topic()].append(json.loads(message.value()))
    finally:
        consumer.close()
    for topic, job_type, interval, minimum in (
        ("hyperliquid", "hyperliquid.read_symbols", 30, 4),
        ("rpc", "rpc.gas", 120, 1),
    ):
        events = messages[topic]
        assert len(events) >= minimum
        assert all(set(event) == {"job_type", "scheduled_at_epoch_seconds"} and
                   event["job_type"] == job_type and
                   event["scheduled_at_epoch_seconds"] % interval == 0 for event in events)
        assert all(b["scheduled_at_epoch_seconds"] - a["scheduled_at_epoch_seconds"] == interval
                   for a, b in zip(events, events[1:]))
