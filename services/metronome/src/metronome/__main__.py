import logging
import signal
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .adapters import KafkaPublisher, PostgresRepository, RedisCache, settings_from_environment
from .core import Metronome, log_event


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        settings = settings_from_environment()
    except ValueError as error:
        log_event(logging.ERROR, "invalid_configuration", message=str(error))
        raise SystemExit(1) from error

    cache = RedisCache(settings["REDIS_HOST"], int(settings["REDIS_PORT"]))
    publisher = KafkaPublisher(settings["KAFKA_BOOTSTRAP_SERVERS"])
    stopping = threading.Event()
    service = Metronome(PostgresRepository(settings), cache, publisher, stopping=stopping.is_set)

    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            if self.path == "/live":
                status = 200
            elif self.path == "/ready":
                status = 200 if service.ready and not stopping.is_set() else 503
            else:
                status = 404
            self.send_response(status)
            self.end_headers()

        def log_message(self, format: str, *args: object) -> None:
            return

    server = ThreadingHTTPServer(("0.0.0.0", 8080), HealthHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    def stop(signum: int, frame: object) -> None:
        stopping.set()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        while not stopping.is_set():
            stopping.wait(service.check())
    finally:
        stopping.set()
        server.shutdown()
        server.server_close()
        thread.join()
        publisher.close()
        cache.close()


if __name__ == "__main__":
    main()
