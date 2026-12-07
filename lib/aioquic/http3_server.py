
import asyncio
import logging
import time
from email.utils import formatdate
from typing import Callable

import aioquic
from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import DataReceived, H3Event, HeadersReceived
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import (
    ConnectionTerminated,
    ProtocolNegotiated,
    QuicEvent,
)

from pathlib import Path
import mimetypes


STATIC_DIR = Path("server-public")
DIAGNOSTIC_INTERVAL = 1.0

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger("http3_server")

ASGI_VERSION = {"spec_version": "2.4", "version": "3.0"}
SERVER_NAME = "aioquic/" + aioquic.__version__


def setStaticDir(path):
    global STATIC_DIR
    STATIC_DIR = path


def as_posix(path: Path):
    return path.relative_to(STATIC_DIR).as_posix()


CUSTOM_HANDLERS = {
    "rtc-check-list": lambda parts: "\n".join(
        list(map(as_posix, STATIC_DIR.rglob("*.7z")))
        + list(map(as_posix, STATIC_DIR.rglob("*.zip")))
        + list(map(as_posix, STATIC_DIR.rglob("*.xz")))
        + list(map(as_posix, STATIC_DIR.rglob("*.tar.gz")))
    )
}


async def custom_handlers(path: str, send):
    parts = path.removeprefix("/").split("/")
    cmd = parts[0]

    if cmd not in CUSTOM_HANDLERS:
        return False

    body = CUSTOM_HANDLERS[cmd](parts[1:])

    await send({
        "type": "http.response.start",
        "status": 200,
        "headers": [
            (b"content-type", b"text/plain"),
            (b"content-length", str(len(body)).encode()),
        ],
    })

    await send({
        "type": "http.response.body",
        "body": body.encode("utf-8"),
        "more_body": False,
    })

    return True


async def application(scope, receive, send):
    path = scope["path"]

    if await custom_handlers(path, send):
        return

    safe_path = path.lstrip("/")
    file_path = (STATIC_DIR / safe_path).resolve()

    try:
        file_path.relative_to(STATIC_DIR.resolve())
    except ValueError:
        file_path = None

    if not file_path or not file_path.is_file():
        body = b"404 Not Found"

        await send({
            "type": "http.response.start",
            "status": 404,
            "headers": [
                (b"content-type", b"text/plain"),
                (b"content-length", str(len(body)).encode()),
            ],
        })

        await send({
            "type": "http.response.body",
            "body": body,
            "more_body": False,
        })
        return

    content_type, _ = mimetypes.guess_type(str(file_path))
    content_type = content_type or "application/octet-stream"

    file_size = file_path.stat().st_size

    await send({
        "type": "http.response.start",
        "status": 200,
        "headers": [
            (b"content-type", content_type.encode()),
            (b"content-length", str(file_size).encode()),
        ],
    })

    chunk_size = 256 * 1024
    file = await asyncio.to_thread(open, file_path, "rb")

    try:
        while True:
            chunk = await asyncio.to_thread(file.read, chunk_size)

            if not chunk:
                break

            await send({
                "type": "http.response.body",
                "body": chunk,
                "more_body": True,
            })

        await send({
            "type": "http.response.body",
            "body": b"",
            "more_body": False,
        })

    finally:
        await asyncio.to_thread(file.close)


class HttpRequestHandler:
    def __init__(
        self,
        connection: H3Connection,
        stream_id: int,
        scope: dict,
        stream_ended: bool,
        transmit: Callable,
        protocol,
    ):
        self.connection = connection
        self.stream_id = stream_id
        self.scope = scope
        self.transmit = transmit
        self.protocol = protocol

        self.queue = asyncio.Queue()
        self.response_started = False

        self.bytes_submitted = 0
        self.started_at = None
        self.last_log = None
        self.finished = False

        if stream_ended:
            self.queue.put_nowait({
                "type": "http.request",
                "body": b"",
                "more_body": False,
            })

    async def receive(self):
        return await self.queue.get()

    async def send(self, message):
        if message["type"] == "http.response.start":
            headers = [
                (b":status", str(message["status"]).encode()),
                (b"server", SERVER_NAME.encode()),
                (b"date", formatdate(time.time(), usegmt=True).encode()),
            ] + message.get("headers", [])

            self.connection.send_headers(
                stream_id=self.stream_id,
                headers=headers,
            )

            self.response_started = True
            self.started_at = time.perf_counter()
            self.last_log = self.started_at

        elif message["type"] == "http.response.body":
            body = message.get("body", b"")
            more_body = message.get("more_body", False)

            self.connection.send_data(
                stream_id=self.stream_id,
                data=body,
                end_stream=not more_body,
            )

            self.bytes_submitted += len(body)

            if not more_body:
                self.finished = True
                self.log_completion()

        self.transmit()

    def log_completion(self):
        if self.started_at is None:
            return

        elapsed = time.perf_counter() - self.started_at

        if elapsed <= 0:
            return

        rate = self.bytes_submitted / elapsed / 1024 / 1024

        logger.info(
            "TRANSFER COMPLETE stream=%d bytes=%d duration=%.2fs avg=%.2f MiB/s",
            self.stream_id,
            self.bytes_submitted,
            elapsed,
            rate,
        )

    async def run(self, app):
        try:
            await app(
                self.scope,
                self.receive,
                self.send,
            )
        except Exception:
            logger.exception("ASGI application error")

            if not self.response_started:
                await self.send({
                    "type": "http.response.start",
                    "status": 500,
                    "headers": [],
                })

                await self.send({
                    "type": "http.response.body",
                    "body": b"Internal Server Error",
                })


class Http3ServerProtocol(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.http = None
        self.handlers = {}
        self.tasks = set()

        self._diagnostic_task = None
        self._diagnostic_started = False

    def start_diagnostics(self):
        if self._diagnostic_started:
            return

        self._diagnostic_started = True
        self._diagnostic_task = asyncio.create_task(
            self.diagnostic_loop()
        )

    def diagnostic_snapshot(self):
        quic = self._quic
        loss = quic._loss

        now = quic._loop.time()
        pacing_at = quic._pacing_at

        # Aggregate application data currently submitted to aioquic.
        total_submitted = sum(
            handler.bytes_submitted
            for handler in self.handlers.values()
        )

        # Internal aioquic fields: useful for diagnostics,
        # but not stable public API.
        stream_limits = []

        for stream_id, stream in quic._streams.items():
            stream_limits.append(
                f"{stream_id}:{getattr(stream, 'max_stream_data_remote', '?')}"
            )

        stream_limits = ",".join(stream_limits) or "-"

        # Some aioquic versions expose different names for RTT.
        latest_rtt = getattr(loss, "latest_rtt", None)
        smoothed_rtt = getattr(loss, "smoothed_rtt", None)
        rtt_variance = getattr(loss, "rtt_variance", None)

        return (
            f"cwnd={loss.congestion_window} "
            f"in_flight={loss.bytes_in_flight} "
            f"rtt={latest_rtt} "
            f"srtt={smoothed_rtt} "
            f"rttvar={rtt_variance} "
            f"pacing_at={pacing_at} "
            f"pacing_delta={None if pacing_at is None else round(pacing_at - now, 6)} "
            f"remote_max_data={getattr(quic, '_remote_max_data', '?')} "
            f"stream_limits=[{stream_limits}] "
            f"submitted={total_submitted}"
        )

    async def diagnostic_loop(self):
        previous_time = time.perf_counter()
        previous_bytes = 0

        try:
            while True:
                await asyncio.sleep(DIAGNOSTIC_INTERVAL)

                now = time.perf_counter()
                elapsed = now - previous_time

                current_bytes = sum(
                    handler.bytes_submitted
                    for handler in self.handlers.values()
                )

                delta = current_bytes - previous_bytes

                throughput = (
                    delta / elapsed / 1024 / 1024
                    if elapsed > 0 else 0
                )

                logger.info(
                    "QUIC DIAG tx_rate=%.2f MiB/s %s",
                    throughput,
                    self.diagnostic_snapshot(),
                )

                previous_time = now
                previous_bytes = current_bytes

        except asyncio.CancelledError:
            pass

    def quic_event_received(self, event: QuicEvent):
        if isinstance(event, ProtocolNegotiated):
            if event.alpn_protocol in H3_ALPN:
                self.http = H3Connection(self._quic)
                self.start_diagnostics()

        if self.http is None:
            return

        for http_event in self.http.handle_event(event):
            self.http_event_received(http_event)

        if isinstance(event, ConnectionTerminated):
            self.handlers.clear()

            if self._diagnostic_task:
                self._diagnostic_task.cancel()

    def http_event_received(self, event: H3Event):
        if isinstance(event, HeadersReceived):
            if event.stream_id in self.handlers:
                return

            headers = []
            method = ""
            raw_path = b"/"

            for name, value in event.headers:
                if name == b":method":
                    method = value.decode()

                elif name == b":path":
                    raw_path = value

                elif name == b":authority":
                    headers.append((b"host", value))

                elif not name.startswith(b":"):
                    headers.append((name, value))

            path, _, query_string = raw_path.partition(b"?")

            client_addr = self._transport.get_extra_info("peername")

            scope = {
                "type": "http",
                "asgi": dict(ASGI_VERSION),
                "http_version": "3",
                "method": method,
                "scheme": "https",
                "path": path.decode(),
                "raw_path": path,
                "query_string": query_string,
                "root_path": "",
                "headers": headers,
                "client": client_addr,
                "server": None,
            }

            handler = HttpRequestHandler(
                connection=self.http,
                stream_id=event.stream_id,
                scope=scope,
                stream_ended=event.stream_ended,
                transmit=self.transmit,
                protocol=self,
            )

            self.handlers[event.stream_id] = handler

            task = asyncio.create_task(handler.run(application))

            self.tasks.add(task)
            task.add_done_callback(
                lambda t, sid=event.stream_id: self.task_done(sid, t)
            )

        elif isinstance(event, DataReceived):
            handler = self.handlers.get(event.stream_id)

            if handler:
                handler.queue.put_nowait({
                    "type": "http.request",
                    "body": event.data,
                    "more_body": not event.stream_ended,
                })

    def task_done(self, stream_id, task):
        self.handlers.pop(stream_id, None)
        self.tasks.discard(task)

    def connection_lost(self, exc):
        if self._diagnostic_task:
            self._diagnostic_task.cancel()

        super().connection_lost(exc)


async def main(
    host: str,
    port: int,
    configuration: QuicConfiguration,
    stop_event: asyncio.Event,
):
    quic_server = await serve(
        host,
        port,
        configuration=configuration,
        create_protocol=Http3ServerProtocol,
    )

    try:
        await stop_event.wait()
    finally:
        quic_server.close()
