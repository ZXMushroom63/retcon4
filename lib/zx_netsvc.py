import os
from pathlib import Path
import hashlib
import json
import shutil
import threading
import asyncio

server = None
server_stop = None

def build_cwd_hashmap(cfgPath):
    cwd = Path(cfgPath).parent
    matches = list(cwd.rglob("*"))
    hashmap = {}
    for match in matches:
        if match.is_dir():
            continue
        hsh = None
        with open(match, "rb") as f:
            hsh = hashlib.sha256(f.read()).hexdigest()
        hashmap[match.relative_to(cwd).as_posix()] = hsh
    return hashmap

def run_server(host, port, configuration, stop_signal):
    from lib.aioquic.http3_server import main

    async def runner():
        stop_event = asyncio.Event()
        async def watch_stop():
            await asyncio.to_thread(stop_signal.wait)
            stop_event.set()

        watcher = asyncio.create_task(watch_stop())
        try:
            await main(host, port, configuration, stop_event)
        finally:
            watcher.cancel()

    asyncio.run(runner())

def start_netsvc(port, window, root):
    global server, server_stop
    if server != None:
        return
    from aioquic.quic.configuration import QuicConfiguration
    from aioquic.h3.connection import H3_ALPN, H3Connection
    from lib.aioquic.http3_server import setStaticDir
    setStaticDir(root.joinpath("server-public"))
    os.makedirs(root.joinpath("server-public"), exist_ok=True)
    configuration = QuicConfiguration(
        is_client=False,
        alpn_protocols=H3_ALPN,
    )
    configuration.initial_max_data = 10485760
    configuration.initial_max_stream_data_bidi_local = 5242880
    ssl_cert_dir = root.joinpath("retconlib").joinpath("ssl")
    configuration.load_cert_chain(
        certfile=ssl_cert_dir.joinpath("cert.pem"),
        keyfile=ssl_cert_dir.joinpath("key.pem"),
    )

    server_stop = threading.Event()
    server = threading.Thread(target=run_server, args=("0.0.0.0", port, configuration, server_stop), kwargs={})
    server.start()

def stop_netsvc():
    global server, server_stop
    if server is None:
        return
    if server_stop is not None:
        server_stop.set()
    server.join(timeout=1)
    if not server.is_alive():
        server = None
        server_stop = None
    else:
        print("Warning: HTTP/3 server did not stop in time.")

def networking_supported():
    try:
        import aioquic
        import cryptography
        return True
    except:
        return False