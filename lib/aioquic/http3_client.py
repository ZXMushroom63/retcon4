import os
import shutil
import asyncio
from urllib.parse import urlsplit
from pathlib import Path
from aioquic.asyncio import QuicConnectionProtocol, connect
from aioquic.h3.connection import H3_ALPN, H3Connection
from aioquic.h3.events import HeadersReceived, DataReceived
from aioquic.quic.configuration import QuicConfiguration


class Http3ClientProtocol(QuicConnectionProtocol):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.http = H3Connection(self._quic)
        self.responses = {}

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

            if "queue" in response:
                if event.data:
                    response["queue"].put_nowait(event.data)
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
            "done": False,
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

    async def download(self, serverPath, writePath, window, chunk_size=256 * 1024):
        path = Path(writePath)
        path.parent.mkdir(parents=True, exist_ok=True)
        response, chunks = await self._request_stream(serverPath)

        bytes_downloaded = 0
        chunkIdx = 0

        with open(path, "wb") as f:
            async for chunk in chunks:
                f.write(chunk)
                chunkIdx += 1
                bytes_downloaded += len(chunk)

                if chunkIdx % 2 == 0 and window is not None:
                    window.evaluate_js(
                        f"globalThis.MONITOR_DOWNLOADS({bytes_downloaded})"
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


async def _download(ip, port, serverPath, writePath, window, verify_ssl):
    async with Http3Client(
        ip,
        port,
        verify_ssl=verify_ssl,
    ) as client:

        return await client.download(
            serverPath,
            writePath,
            window
        )


def fetch_text(ip, port, serverPath, verify_ssl=False):
    return asyncio.run(
        _fetch_text(ip, port, serverPath, verify_ssl)
    )


def download(ip, port, serverPath, writePath, window, verify_ssl=False):
    try:
        os.remove(writePath + ".download")
    except:
        pass
    res = asyncio.run(
        _download(ip, port, serverPath, writePath + ".download", window, verify_ssl)
    )
    targPath = Path(writePath)
    baseName = targPath.stem
    tries = 1
    while targPath.exists():
        print(targPath)
        targPath = targPath.with_stem(baseName + f"_({tries})")
        tries+=1
    shutil.move(Path(writePath + ".download"), targPath)
    return res