import asyncio
import logging
import time
from email.utils import formatdate
from typing import Callable

import aioquic
from aioquic.asyncio import QuicConnectionProtocol, serve
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import (
    DataReceived,
    H3Event,
    HeadersReceived,
)
from aioquic.quic.configuration import QuicConfiguration
from aioquic.quic.events import (
    ConnectionTerminated,
    ProtocolNegotiated,
    QuicEvent,
)

import os
from pathlib import Path
import mimetypes

# Define the directory you want to serve files from
STATIC_DIR = Path("server-public")

async def application(scope, receive, send):    
    path = scope["path"]
    if path == "/":
        file_path = STATIC_DIR / "index.html"
    else:
        safe_path = path.lstrip("/")
        file_path = (STATIC_DIR / safe_path).resolve()
        if not str(file_path).startswith(str(STATIC_DIR.resolve())):
            file_path = None
    if file_path and file_path.is_file():
        content_type, _ = mimetypes.guess_type(str(file_path))
        content_type = content_type or "application/octet-stream"
        loop = asyncio.get_running_loop()
        body = await loop.run_in_executor(None, file_path.read_bytes)
        
        await send({
            "type": "http.response.start",
            "status": 200,
            "headers": [
                (b"content-type", content_type.encode()),
                (b"content-length", str(len(body)).encode()),
            ],
        })
        await send({
            "type": "http.response.body",
            "body": body,
        })
    else:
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
        })

#logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger("http3_server")

ASGI_VERSION = {"spec_version": "2.4", "version": "3.0"}
SERVER_NAME = "aioquic/" + aioquic.__version__

AsgiApplication = Callable


class HttpRequestHandler:
    def __init__(
        self,
        connection: H3Connection,
        stream_id: int,
        scope: dict,
        stream_ended: bool,
        transmit: Callable,
    ):
        self.connection = connection
        self.stream_id = stream_id
        self.scope = scope
        self.transmit = transmit
        self.queue = asyncio.Queue()
        self.response_started = False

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

        elif message["type"] == "http.response.body":
            more_body = message.get("more_body", False)

            self.connection.send_data(
                stream_id=self.stream_id,
                data=message.get("body", b""),
                end_stream=not more_body,
            )

        self.transmit()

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
        print("Inited http/3 server protocol")
        self.http = None
        self.handlers = {}
        self.tasks = set()

    def quic_event_received(self, event: QuicEvent):
        print("QUIC EVENT:", event)
        if isinstance(event, ProtocolNegotiated):
            print("Protocol negotiated:", event.alpn_protocol)
            if event.alpn_protocol in H3_ALPN:
                self.http = H3Connection(self._quic)

        if self.http is None:
            return

        for http_event in self.http.handle_event(event):
            self.http_event_received(http_event)

        if isinstance(event, ConnectionTerminated):
            self.handlers.clear()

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
            )

            self.handlers[event.stream_id] = handler

            task = asyncio.create_task(
                handler.run(application)
            )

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


async def main(
    host: str,
    port: int,
    configuration: QuicConfiguration,
    stop_event: asyncio.Event,
):
    print("http/3 main called")
    quic_server = await serve(
        host,
        port,
        configuration=configuration,
        create_protocol=Http3ServerProtocol,
    )

    try:
        await stop_event.wait()
    finally:
        print("Stopping HTTP/3 server...")
        quic_server.close()
        print("HTTP/3 server stopped.")