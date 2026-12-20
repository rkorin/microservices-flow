import json
import logging
import time
from dataclasses import dataclass
from typing import Callable, Protocol

LOGGER = logging.getLogger("metronome")


@dataclass(frozen=True)
class Definition:
    schedule_id: str
    job_type: str
    interval_seconds: int
    cache_ttl_seconds: int

    @property
    def key(self) -> str:
        return "metronome:" + self.schedule_id


@dataclass(frozen=True)
class Schedule:
    key: str
    job_type: str
    interval_seconds: int
    next_fire_at: int


class DependencyError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


class Repository(Protocol):
    def all_enabled(self) -> list[Definition]: ...
    def get_enabled(self, schedule_id: str) -> Definition | None: ...


class Cache(Protocol):
    def keys(self) -> list[str]: ...
    def create_snapshot(self, definitions: list[Definition], now: int) -> None: ...
    def get(self, key: str) -> Schedule | None: ...
    def restore(self, key: str, definition: Definition | None, now: int) -> bool: ...
    def advance(self, key: str, next_fire_at: int) -> None: ...
    def ping(self) -> None: ...


class Publisher(Protocol):
    def send(self, topic: str, payload: dict[str, object]) -> None: ...


def boundary(now: int, interval: int) -> int:
    return (now // interval + 1) * interval


def sleep_seconds(schedules: list[Schedule], now: int) -> int:
    if not schedules:
        return 120
    return min(max(0, min(s.next_fire_at for s in schedules) - now) + 1, 120)


def log_event(level: int, event: str, **fields: object) -> None:
    LOGGER.log(level, json.dumps({"event": event, **fields}, separators=(",", ":")))


class Metronome:
    def __init__(
        self,
        repository: Repository,
        cache: Cache,
        publisher: Publisher,
        clock: Callable[[], float] = time.time,
        stopping: Callable[[], bool] = lambda: False,
    ):
        self.repository = repository
        self.cache = cache
        self.publisher = publisher
        self.clock = clock
        self.stopping = stopping
        self.consecutive_errors = 0
        self.errors_this_iteration = 0
        self.ready = False

    def report_error(self, error: DependencyError) -> bool:
        self.errors_this_iteration += 1
        self.consecutive_errors += 1
        self.ready = False
        payload: dict[str, object] = {
            "service": "metronome",
            "error_type": error.kind,
            "message": error.message,
            "occurred_at_epoch_seconds": int(self.clock()),
            "consecutive_errors": self.consecutive_errors,
        }
        log_event(logging.ERROR, "service_error", **payload)
        try:
            self.publisher.send("metronome.errors", payload)
        except DependencyError as report_failure:
            log_event(logging.ERROR, "error_publication_failed", error_type=report_failure.kind,
                      message=report_failure.message)
        if self.consecutive_errors >= 5:
            self.consecutive_errors = 0
            return True
        return False

    def check(self) -> int:
        self.errors_this_iteration = 0
        schedules: list[Schedule] = []
        try:
            self.cache.ping()
            keys = self.cache.keys()
            if not keys:
                definitions = self.repository.all_enabled()
                if definitions:
                    self.cache.create_snapshot(definitions, int(self.clock()))
                    keys = self.cache.keys()

            for key in keys:
                if self.stopping():
                    return 0
                schedule = self.cache.get(key)
                if schedule is None:
                    if not key.startswith("metronome:") or key == "metronome:keys":
                        raise DependencyError("redis", "Invalid schedule key in cache")
                    definition = self.repository.get_enabled(key[len("metronome:"):])
                    if not self.cache.restore(key, definition, int(self.clock())):
                        self.ready = False
                        return 1
                    if definition is None:
                        continue
                    schedule = self.cache.get(key)
                    if schedule is None:
                        self.ready = False
                        return 1

                if schedule.next_fire_at <= int(self.clock()):
                    if self.stopping():
                        return 0
                    try:
                        self.cache.ping()
                        self.publisher.send(schedule.job_type.split(".", 1)[0], {
                            "job_type": schedule.job_type,
                            "scheduled_at_epoch_seconds": schedule.next_fire_at,
                        })
                    except DependencyError as error:
                        if error.kind == "redis":
                            raise
                        if self.report_error(error):
                            return 3600
                    else:
                        next_fire_at = boundary(int(self.clock()), schedule.interval_seconds)
                        self.cache.advance(key, next_fire_at)
                        schedule = Schedule(key, schedule.job_type, schedule.interval_seconds, next_fire_at)
                schedules.append(schedule)
        except DependencyError as error:
            self.ready = False
            return 3600 if self.report_error(error) else 120

        self.ready = self.errors_this_iteration == 0
        if self.errors_this_iteration == 0:
            self.consecutive_errors = 0
        return sleep_seconds(schedules, int(self.clock()))
