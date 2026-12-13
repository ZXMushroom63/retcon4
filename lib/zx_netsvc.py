# DEPRECATED!

from pathlib import Path
from urllib.parse import quote
import os
from pathlib import Path
import hashlib
import threading
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import mimetypes
from urllib.parse import unquote, urlparse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
import http.client
import time
from lib.utils import root

server = None
server_thread = None

def build_cwd_hashmap(cfgPath):
    cwd = Path(cfgPath).parent
    matches = list(cwd.rglob("*"))
    hashmap = {}
    for match in matches:
        if match.is_dir():
            continue
        with open(match, "rb") as f:
            hsh = hashlib.sha256(f.read()).hexdigest()
        hashmap[match.relative_to(cwd).as_posix()] = hsh
    return hashmap


CUSTOM_HANDLERS = {
    "rtc-check-list": lambda base_dir, parts: "\n".join(
        match.relative_to(base_dir).as_posix()
        for pattern in ("*.7z", "*.zip", "*.xz", "*.tar.gz")
        for match in base_dir.rglob(pattern)
        if match.is_file()
    )
}

class AppHTTPRequestHandler(BaseHTTPRequestHandler):
    chunk_size = 256 * 1024

    def __init__(self, *args, base_dir: Path, **kwargs):
        self.base_dir = base_dir.resolve()
        super().__init__(*args, **kwargs)

    def handle_custom_path(self, path: str) -> bool:
        parts = path.removeprefix("/").split("/")
        handler = CUSTOM_HANDLERS.get(parts[0])
        if handler is None:
            return False
        self._send_text(200, handler(self.base_dir, parts[1:]))
        return True

    def do_GET(self) -> None:
        raw_path = unquote(urlparse(self.path).path)

        if self.handle_custom_path(raw_path):
            print("path handled")
            return

        candidate = (self.base_dir / raw_path.lstrip("/")).resolve()
        try:
            candidate.relative_to(self.base_dir)
        except ValueError:
            self._send_text(404, "404 Not Found")
            return

        if not candidate.is_file():
            self._send_text(404, "404 Not Found")
            return

        content_type, _ = mimetypes.guess_type(str(candidate))
        self.send_response(200)
        self.send_header("Content-Type", content_type or "application/octet-stream")
        self.send_header("Content-Length", str(candidate.stat().st_size))
        self.end_headers()

        with open(candidate, "rb") as file_obj:
            while chunk := file_obj.read(self.chunk_size):
                self.wfile.write(chunk)

    def _send_text(self, status: int, text: str) -> None:
        payload = text.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, format: str, *args) -> None:
        pass

def start_netsvc(port, window):
    global server, server_thread
    if server is not None:
        return

    static_dir = Path(root).joinpath("server-public")
    static_dir.mkdir(parents=True, exist_ok=True)

    handler = partial(AppHTTPRequestHandler, base_dir=static_dir)
    httpd = ThreadingHTTPServer(("0.0.0.0", port), handler)

    server = httpd
    server_thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    server_thread.start()


def stop_netsvc():
    global server, server_thread
    if server is None:
        return

    httpd = server
    thread = server_thread
    server = None
    server_thread = None

    httpd.shutdown()
    httpd.server_close()
    if thread is not None:
        thread.join(timeout=2)
        if thread.is_alive():
            print("Warning: HTTP server did not stop in time.")


def networking_supported():
    return True

def _format_host(ip, port):
    host = f"[{ip}]" if ":" in str(ip) and not str(ip).startswith("[") else str(ip)
    return f"{host}:{port}"


def _normalize_path(path):
    if not path.startswith("/"):
        path = "/" + path
    return quote(path, safe="/%:@!$&'()*+,;=-._~")


# todo: download one target per host, re-evaluate queue after each finished download
active_connections = []
cart = []

_executor = ThreadPoolExecutor(2)
def download(ip, port, path, destination, window):
    timeout=30
    chunk_size=65536
    out_path = destination
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = out_path.with_name(f".{out_path.name}.tmp")

    conn = http.client.HTTPConnection(str(ip), int(port), timeout=timeout)
    active_connections.append(conn)
    try:
        conn.request(
            "GET",
            _normalize_path(path),
            headers={"Host": _format_host(ip, port), "Connection": "close"},
        )
        resp = conn.getresponse()
        if resp.status != 200:
            resp.read()
            raise RuntimeError(f"HTTP {resp.status} {resp.reason} for {path}")
        last_time = time.monotonic()
        sz = 0
        content_length = int(resp.getheader("Content-Length").strip())
        with open(tmp_path, "wb") as f:
            while True:
                chunk = resp.read(chunk_size)
                if not chunk:
                    break
                f.write(chunk)
                sz += len(chunk)
                if ((time.monotonic() - last_time) > 0.5):
                    window.evaluate_js(
                        f"globalThis.MONITOR_DOWNLOADS({sz}, {content_length})"
                    )

        i = 1
        while out_path.exists():
            out_path = out_path.with_name(f"{out_path.stem.rsplit('_(', 1)[0]}_({i}){out_path.suffix}")
            i += 1
        tmp_path.replace(out_path)
        return str(out_path)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink()
        raise
    finally:
        conn.close()

def fetch_text(ip, port, path, timeout=30):
    def fetch():
        req = urllib.request.Request(
            f"http://{ip}:{port}{_normalize_path(path)}",
            headers={"Host": _format_host(ip, port), "Connection": "close"}
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode(
                r.headers.get_content_charset() or "utf-8",
                errors="replace"
            )

    try:
        return _executor.submit(fetch).result(timeout=timeout + 5)
    except Exception as e:
        raise RuntimeError(f"fetch err: {ip}:{port}{path}: {e}") from e