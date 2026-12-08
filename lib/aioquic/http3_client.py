
import os
import shutil
import asyncio
import logging
import time

from urllib.parse import urlsplit
from pathlib import Path

from aioquic.asyncio import QuicConnectionProtocol, connect
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import HeadersReceived, DataReceived
from aioquic.quic.configuration import QuicConfiguration


logger = logging.getLogger("http3_client")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

DIAGNOSTIC_INTERVAL = 1.0


class Http3ClientProtocol(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.http = H3Connection(self._quic)
        self.responses = {}

        # Lifetime counters
        self.rx_bytes = 0
        self.dequeued_bytes = 0
        self.written_bytes = 0

        self.write_time = 0.0
        self.window_time = 0.0
        self.window_calls = 0

        self.last_diag = time.perf_counter()
        self.last_rx = 0
        self.last_dequeued = 0
        self.last_written = 0

        self.diag_task = asyncio.create_task(
            self.diagnostic_loop()
        )

    def diagnostic_snapshot(self):
        quic = self._quic
        loss = quic._loss

        now = quic._loop.time()
        pacing_at = quic._pacing_at

        streams = []

        for stream_id, stream in quic._streams.items():
            streams.append(
                f"{stream_id}:"
                f"local_max={getattr(stream, 'max_stream_data_local', '?')}"
            )

        active_queues = sum(
            response["queue"].qsize()
            for response in self.responses.values()
            if "queue" in response
        )

        queued_bytes = sum(
            response.get("queued_bytes", 0)
            - response.get("dequeued_bytes", 0)
            for response in self.responses.values()
            if "queue" in response
        )

        return (
            f"cwnd={loss.congestion_window} "
            f"in_flight={loss.bytes_in_flight} "
            f"rtt={getattr(loss, 'latest_rtt', None)} "
            f"srtt={getattr(loss, 'smoothed_rtt', None)} "
            f"rttvar={getattr(loss, 'rtt_variance', None)} "
            f"pacing_at={pacing_at} "
            f"pacing_delta={None if pacing_at is None else round(pacing_at - now, 6)} "
            f"local_max_data={getattr(quic, '_local_max_data', '?')} "
            f"remote_max_data={getattr(quic, '_remote_max_data', '?')} "
            f"streams=[{','.join(streams)}] "
            f"queue_items={active_queues} "
            f"queued_bytes={queued_bytes / 1048576:.2f} MiB"
        )

    async def diagnostic_loop(self):
        try:
            while True:
                await asyncio.sleep(DIAGNOSTIC_INTERVAL)

                now = time.perf_counter()
                elapsed = now - self.last_diag

                if elapsed <= 0:
                    continue

                rx_delta = self.rx_bytes - self.last_rx
                dequeue_delta = self.dequeued_bytes - self.last_dequeued
                write_delta = self.written_bytes - self.last_written

                logger.info(
                    "CLIENT DIAG "
                    "rx=%.2f MiB/s "
                    "dequeued=%.2f MiB/s "
                    "written=%.2f MiB/s "
                    "write_cpu=%.2f%% "
                    "window_calls=%d "
                    "%s",
                    rx_delta / elapsed / 1048576,
                    dequeue_delta / elapsed / 1048576,
                    write_delta / elapsed / 1048576,
                    (
                        self.write_time / elapsed * 100
                    ),
                    self.window_calls,
                    self.diagnostic_snapshot(),
                )

                self.last_diag = now
                self.last_rx = self.rx_bytes
                self.last_dequeued = self.dequeued_bytes
                self.last_written = self.written_bytes

        except asyncio.CancelledError:
            pass

    def quic_event_received(self, event):
        for http_event in self.http.handle_event(event):
            self.http_event_received(http_event)

    def _finish_response(self, response):
        if not response.get("finished", False):
            response["finished"] = True
            response["queue"].put_nowait(None)

    def http_event_received(self, event):
        response = self.responses.get(event.stream_id)

        if response is None:
            return

        if isinstance(event, HeadersReceived):
            for name, value in event.headers:
                if name == b":status":
                    response["status"] = int(value)
                else:
                    response["headers"][name.decode()] = value.decode(
                        errors="replace"
                    )

            if event.stream_ended:
                if "queue" in response:
                    self._finish_response(response)
                else:
                    response["done"].set()

        elif isinstance(event, DataReceived):
            data_len = len(event.data)
            self.rx_bytes += data_len
            response["received_bytes"] = (
                response.get("received_bytes", 0) + data_len
            )

            if "queue" in response:
                if event.data:
                    response["queue"].put_nowait(event.data)
                    response["queued_bytes"] += data_len
            else:
                response["body"].extend(event.data)

            if event.stream_ended:
                if "queue" in response:
                    self._finish_response(response)
                else:
                    response["done"].set()

    async def get_stream(self, path, host):
        stream_id = self._quic.get_next_available_stream_id()

        response = {
            "status": None,
            "headers": {},
            "queue": asyncio.Queue(),
            "finished": False,
            "received_bytes": 0,
            "queued_bytes": 0,
            "dequeued_bytes": 0,
            "written_bytes": 0,
        }

        self.responses[stream_id] = response

        self.http.send_headers(
            stream_id=stream_id,
            headers=[
                (b":method", b"GET"),
                (b":scheme", b"https"),
                (b":authority", host.encode()),
                (b":path", path.encode()),
                (b"user-agent", b"aioquic-http3-client"),
            ],
            end_stream=True,
        )

        self.transmit()

        async def chunks():
            try:
                while True:
                    item = await response["queue"].get()

                    if item is None:
                        break

                    size = len(item)

                    response["dequeued_bytes"] += size
                    self.dequeued_bytes += size

                    yield item

            finally:
                self.responses.pop(stream_id, None)

        return response, chunks()

    async def get(self, path, host):
        stream_id = self._quic.get_next_available_stream_id()

        response = {
            "status": None,
            "headers": {},
            "body": bytearray(),
            "done": asyncio.Event(),
        }

        self.responses[stream_id] = response

        self.http.send_headers(
            stream_id=stream_id,
            headers=[
                (b":method", b"GET"),
                (b":scheme", b"https"),
                (b":authority", host.encode()),
                (b":path", path.encode()),
                (b"user-agent", b"aioquic-http3-client"),
            ],
            end_stream=True,
        )

        self.transmit()

        try:
            await asyncio.wait_for(response["done"].wait(), timeout=30)
        except asyncio.TimeoutError:
            self.responses.pop(stream_id, None)
            raise TimeoutError(f"HTTP/3 request timed out: {path}")

        self.responses.pop(stream_id, None)

        return {
            "status": response["status"],
            "headers": response["headers"],
            "body": bytes(response["body"]),
        }

    def connection_lost(self, exc):
        if self.diag_task:
            self.diag_task.cancel()

        super().connection_lost(exc)


class Http3Client:
    def __init__(self, host, port=4433, verify_ssl=False):
        self.host = host
        self.port = port

        self.configuration = QuicConfiguration(
            is_client=True,
            alpn_protocols=H3_ALPN,
        )

        if not verify_ssl:
            self.configuration.verify_mode = 0

        self.connection = None
        self.protocol = None

    async def _request_stream(self, path):
        return await self.protocol.get_stream(
            path,
            f"{self.host}:{self.port}",
        )

    async def __aenter__(self):
        self.connection = connect(
            self.host,
            self.port,
            configuration=self.configuration,
            create_protocol=Http3ClientProtocol,
        )

        self.protocol = await self.connection.__aenter__()
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.connection.__aexit__(exc_type, exc, tb)

    async def get(self, path="/"):
        return await self.protocol.get(
            path,
            f"{self.host}:{self.port}",
        )

    async def download(
        self,
        serverPath,
        writePath,
        window,
        chunk_size=256 * 1024,
    ):
        path = Path(writePath)
        path.parent.mkdir(parents=True, exist_ok=True)

        response, chunks = await self._request_stream(serverPath)

        bytes_downloaded = 0
        chunkIdx = 0

        start = time.perf_counter()

        with open(path, "wb") as f:
            async for chunk in chunks:
                # Measure synchronous file-writing time.
                t0 = time.perf_counter()
                f.write(chunk)
                write_elapsed = time.perf_counter() - t0

                self.protocol.write_time += write_elapsed

                size = len(chunk)
                bytes_downloaded += size
                self.protocol.written_bytes += size
                response["written_bytes"] += size

                chunkIdx += 1

                if False and chunkIdx % 16 == 0 and window is not None:
                    t0 = time.perf_counter()

                    window.evaluate_js(
                        f"globalThis.MONITOR_DOWNLOADS({bytes_downloaded})"
                    )

                    self.protocol.window_time += (
                        time.perf_counter() - t0
                    )
                    self.protocol.window_calls += 1

        elapsed = time.perf_counter() - start

        received = response["received_bytes"]

        logger.info(
            "DOWNLOAD COMPLETE "
            "bytes=%d "
            "received=%d "
            "duration=%.3fs "
            "throughput=%.2f MiB/s "
            "avg_write_time=%.3fms "
            "window_time=%.3fs "
            "window_calls=%d",
            bytes_downloaded,
            received,
            elapsed,
            bytes_downloaded / elapsed / 1048576,
            (
                self.protocol.write_time * 1000 / chunkIdx
                if chunkIdx else 0
            ),
            self.protocol.window_time,
            self.protocol.window_calls,
        )

        return {
            "status": response["status"],
            "headers": response["headers"],
            "bytes_downloaded": bytes_downloaded,
            "path": str(path),
        }


async def _fetch_text(ip, port, server_path, verify_ssl):
    async with Http3Client(
        ip,
        port,
        verify_ssl=verify_ssl,
    ) as client:
        response = await client.get(server_path)
        return response["body"].decode(errors="replace")


async def _download(
    ip,
    port,
    serverPath,
    writePath,
    window,
    verify_ssl,
):
    async with Http3Client(
        ip,
        port,
        verify_ssl=verify_ssl,
    ) as client:
        return await client.download(
            serverPath,
            writePath,
            window,
        )


def fetch_text(ip, port, serverPath, verify_ssl=False):
    return asyncio.run(
        _fetch_text(ip, port, serverPath, verify_ssl)
    )


def download(
    ip,
    port,
    serverPath,
    writePath,
    window,
    verify_ssl=False,
):
    try:
        os.remove(writePath + ".download")
    except FileNotFoundError:
        pass

    res = asyncio.run(
        _download(
            ip,
            port,
            serverPath,
            writePath + ".download",
            window,
            verify_ssl,
        )
    )

    targPath = Path(writePath)
    baseName = targPath.stem
    tries = 1

    while targPath.exists():
        targPath = targPath.with_stem(baseName + f"_({tries})")
        tries += 1

    shutil.move(Path(writePath + ".download"), targPath)

    return res