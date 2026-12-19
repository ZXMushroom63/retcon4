from collections import deque
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, as_completed, wait
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path, PurePosixPath
import shutil
import socket
import subprocess
import sys
import threading
from threading import Thread
import time
import urllib.error
from urllib.error import URLError
import urllib.request
from urllib.request import Request, urlopen
from urllib.parse import quote, urlsplit

from lib.settings.zx_settings import read_cfg
from lib.utils import make_thread, root, get_broadcast_map
RETCON4_PORT = 1337
MTU = 900

assets = []
registry = {}
adv_server = None
http_server = None
receive_thread = None
retcli_window = None
server_processing = True

class ReuseServer(ThreadingHTTPServer):
    allow_reuse_address = True
class AssetHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        digest = urlsplit(self.path).path.lstrip("/")
        relative_path = next(
            (path for path, sha in assets if sha == digest),
            None,
        )
        if relative_path is None:
            self.send_error(404)
            return
        file_path = root.joinpath("server-private").joinpath("torrent_cache") / relative_path
        if not file_path.is_file():
            self.send_error(404)
            return

        size = file_path.stat().st_size
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(size))
        self.end_headers()
        try:
            with file_path.open("rb") as file:
                remaining = size
                while remaining > 0:
                    chunk = file.read(min(64 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass


def theReceiver():
    global registry
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("", RETCON4_PORT))
        while True:
            payload, (server_ip, _) = sock.recvfrom(2048)
            now = time.time()
            fields = payload.rstrip(b"\0").split(b"\0")
            for i in range(0, len(fields), 2):
                filename = PurePosixPath(fields[i].decode()).name
                digest = fields[i + 1].decode()
                if digest not in registry:
                    registry[digest] = {"filename": filename, "advertisers": {}}
                registry[digest]["advertisers"][server_ip] = now
            for digest in list(registry):
                for ip in list(registry[digest]["advertisers"]):
                    if now - registry[digest]["advertisers"][ip] > 60:
                        del registry[digest]["advertisers"][ip]
                if not registry[digest]["advertisers"]:
                    del registry[digest]
def bencode(obj):
    if isinstance(obj, int) and not isinstance(obj, bool):
        return f"i{obj}e".encode("ascii")
    if isinstance(obj, bytes):
        return f"{len(obj)}:".encode("ascii") + obj
    if isinstance(obj, str):
        raw = obj.encode("utf-8")
        return f"{len(raw)}:".encode("ascii") + raw
    if isinstance(obj, list):
        return b"l" + b"".join(bencode(item) for item in obj) + b"e"
    if isinstance(obj, dict):
        items = []
        for k,v in obj.items():
            items.append((k, bencode(v)))
        items.sort(key=lambda pair: pair[0])
        return b"d" + b"".join(bencode(k)+v for k,v in items) + b"e"

def make_torrent(src: Path, out: Path):
    size = src.stat().st_size
    piece_hashes = bytearray()
    PIECE_LENGTH = 8 * 1024 * 1024
    with open(src, "rb") as f:
        while True:
            chunk = f.read(PIECE_LENGTH)
            if not chunk:
                break
            piece_hashes.extend(hashlib.sha1(chunk).digest())
    metainfo = {
        b"info": {
            b"name": src.name.encode("utf-8"),
            b"length": size,
            b"piece length": PIECE_LENGTH,
            b"pieces": bytes(piece_hashes)
        },
        b"created by": "RETCON4"
    }
    out.write_bytes(bencode(metainfo))

ADV_DELAY = 5
def theAdvertiser(window):
    global assets
    global server_processing
    qbt = find_qbt()
    cfg = read_cfg()
    base_path = root.joinpath("server-private").joinpath("torrent_cache")
    broadcast = get_broadcast_map()[cfg["HostAddress"]]
    print("Using broadcast address: " + broadcast)
    port = RETCON4_PORT
    search_path = root.joinpath("server-public")
    archives: list[Path] = [match.absolute() for pattern in ("*.7z", "*.zip", "*.xz", "*.tar.gz") for match in search_path.rglob(pattern) if match.is_file()]
    for archive in archives:
        if not base_path.joinpath(archive.name + ".torrent").exists():
            _writeln(f"building .torrent for: {archive.stem}")
            make_torrent(archive, base_path.joinpath(archive.relative_to(search_path)).with_name(archive.name + ".torrent"))
    files = list(base_path.rglob("*.torrent"))
    for path in files:
        if not path.is_file():
            continue
        if not search_path.joinpath(path.relative_to(base_path)).with_name(path.name.replace(".torrent", "")).exists():
            try:
                path.unlink()
            except:
                print("unlink failed: " + path.name)
            continue
        subprocess.Popen(
            [
                qbt,
                f"--profile={root.joinpath("server-private").absolute()}",
                f"--save-path={root.joinpath("server-public").absolute()}",
                f"{path.absolute()}"
            ],
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
        relative_path = path.relative_to(base_path).as_posix()
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assets.append((relative_path, digest))
        _writeln(f"mapped {relative_path} to {digest}")
    server_processing = False
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        while True:
            packet = bytearray()
            pair_count = 0
            for relative_path, digest in assets:
                pair = (
                    relative_path.encode("utf-8") + b"\0"
                    + digest.encode("ascii") + b"\0"
                )
                if len(packet) + len(pair) > MTU:
                    if pair_count:
                        sock.sendto(packet, (broadcast, port)) #
                        time.sleep(ADV_DELAY)
                    packet = bytearray()
                    pair_count = 0
                if len(pair) <= MTU:
                    packet.extend(pair)
                    pair_count += 1
            if pair_count:
                sock.sendto(packet, (broadcast, port)) #
                time.sleep(ADV_DELAY)
            time.sleep(1)

def _write(x):
    retcli_window.evaluate_js(f"PT2write(`{x.replace("\\", "\\\\")}`)")

def _writeln(x):
    retcli_window.evaluate_js(f"PT2writeln(`{x.replace("\\", "\\\\")}`)")

def _clear():
    retcli_window.evaluate_js(f"PT2clear()")

tui_frozen = False
def handle_cli(cmd):
    global tui_frozen
    if cmd == "freeze":
        tui_frozen = True
        _writeln("+refreshes frozen \x1b]8;;unfreeze\x07(unfreeze)\x1b]8;;\x07")
    elif cmd == "unfreeze":
        tui_frozen = False
        _writeln("+refreshes resumed")
    elif cmd.startswith("dl:"):
        sha = cmd.removeprefix("dl:")
        _writeln(f"+download requested for {sha[0:7]}...")
        _writeln(f"  AKA: \"{registry[sha]["filename"]}\"")
        _writeln("  FROM: " + ", ".join(registry[sha]["advertisers"].keys()))
        dest = root.joinpath("server-private").joinpath("torrent_cache").joinpath(registry[sha]["filename"])
        advertisers = registry[sha]["advertisers"]
        newest_peer = max(advertisers, key=advertisers.get)
        _writeln(f"  USING: {newest_peer}: {int(time.time() - advertisers[newest_peer])}s old")
        art = "    █████████████:    ███  █ █  ███:    █████ █ █████:    ██  █ █ █  ██:    ██████ ██████:    █████████████"
        for letter in sha:
            art = art.replace("█", letter, 1)
        artlines = art.split(":")
        for part in artlines:
            _writeln(part)
        if dest.exists():
            _writeln(f"  ERR: You already have this .torrent!")
            return
        urllib.request.urlretrieve(f"http://{newest_peer}:{RETCON4_PORT}/{sha.strip()}", str(dest.absolute()))
        subprocess.Popen(
            [
                find_qbt(),
                f"--profile={root.joinpath("server-private").absolute()}",
                f"--save-path={root.joinpath("server-public").absolute()}",
                f"{dest.absolute()}"
            ],
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True
        )
        _writeln(f"  Registered .torrent into QBT")
        

def tui_loop():
    global tui_frozen
    global server_processing
    global registry
    while server_processing:
        time.sleep(0.1)
    _writeln("[63] GUI is awaiting incoming data...")
    _writeln("(note: the server is running fine in the background)")
    while True:
        while len(registry.keys()) == 0 or tui_frozen:
            time.sleep(0.25)
        _clear()
        _writeln("] RETCON4 DECENTRALISED FILE NETWORK")
        time.sleep(0.04)
        peers = set()
        listings = registry.keys()
        sorted_listings = sorted(
            listings,
            key=lambda listing: registry[listing]["filename"].casefold(),
        )
        for listing in sorted_listings:
            asset = registry[listing]
            peers.update(asset["advertisers"])
            _writeln(f"  \x1b]8;;dl:{listing}\x07{asset["filename"]}\x1b]8;;\x07 [M{len(asset["advertisers"])}]")
            time.sleep(0.04)
        _writeln(f"] peers: {", ".join(peers)}")
        _writeln(f"] refresh cycle: 10 seconds  \x1b]8;;freeze\x07(freeze)\x1b]8;;\x07")
        _writeln("")
        time.sleep(10)

def find_qbt():
    microslop = sys.platform.startswith("win")
    out_path = None
    if not microslop:
        if shutil.which("qbittorrent") == None:
            return None
        out_path = Path(shutil.which("qbittorrent")).absolute() #use PATH on linux
    else:
        candidates = [
            Path("C:\\Program Files (x86)\\qBittorrent"),
            Path("C:\\Program Files\\qBittorrent")
        ]
        for candidate in candidates:
            if candidate.exists() and candidate.joinpath("qbittorrent.exe").exists():
                out_path = candidate.joinpath("qbittorrent.exe").absolute()
                break
    return out_path
        

def hServerFn():
    print("SERVING")
    rr = ReuseServer(("0.0.0.0", RETCON4_PORT), AssetHandler)
    rr.serve_forever()

def patch_qbt_config(confpath):
    from lib.settings.zx_settings import read_cfg
    cfg = read_cfg()
    netif_ipv4 = cfg["HostAddress"]
    config = {}
    if confpath.exists():
        txt = ""
        with open(confpath, "r") as f:
            txt = f.read().replace("\r\n", "\n")
        seg = txt.split("\n[")
        for s in seg:
            body = s.split("]\n")
            subcfg = body[0].strip().replace("[", "")
            if not subcfg in config:
                config[subcfg] = {}
            rest = body[1].split("\n")
            for r in rest:
                if "=" in r:
                    kv = r.split("=")
                    config[subcfg][kv[0]] = "".join(kv[1:])
    if not "BitTorrent" in config:
        config["BitTorrent"] = {}
    if not "GUI" in config:
        config["GUI"] = {}
    if not "Application" in config:
        config["Application"] = {}
    if not "Network" in config:
        config["Network"] = {}
    if not "AddNewTorrentDialog" in config:
        config["AddNewTorrentDialog"] = {}
    if not "Preferences" in config:
        config["Preferences"] = {}
    if not "LegalNotice" in config:
        config["LegalNotice"] = {}
    config["BitTorrent"]["Session\\DHTEnabled"] = "false"
    config["BitTorrent"]["Session\\PeXEnabled"] = "true"
    config["BitTorrent"]["MergeTrackersEnabled"] = "true"
    config["BitTorrent"]["Session\\MaxUploads"] = "-1"
    config["BitTorrent"]["Session\\MaxUploadsPerTorrent"] = "-1"
    config["BitTorrent"]["Session\\QueueingSystemEnabled"] = "false"
    config["BitTorrent"]["Session\\SeedChokingAlgorithm"] = "RoundRobin"
    config["BitTorrent"]["Session\\Port"] = "64269"
    config["BitTorrent"]["Session\\SSL\\Port"] = "64268"
    config["BitTorrent"]["Session\\InterfaceAddress"] = netif_ipv4
    config["AddNewTorrentDialog"]["Enabled"] = "false"
    config["GUI"]["Log\\Enabled"] = "true"
    config["Network"]["PortForwardingEnabled"] = "false"
    config["GUI"]["Notifications\\Enabled"] = "false"
    config["LegalNotice"]["Accepted"] = "true"
    config["Application"]["InstanceName"] = "retcon4 torrenting"
    config["Preferences"]["Advanced\\confirmTorrentDeletion"] = "false"
    config["Application"]["GUI\\Notifications\\TorrentAdded"] = "false"
    with open(confpath, "w") as w:
        out = ""
        for k in config.keys():
            out += f"[{k}]\n"
            d = config[k]
            for l in d.keys():
                out += f"{l}={d[l]}\n"
            out += "\n"
        w.write(out)

def start_server(window):
    global adv_server
    global http_server
    global receive_thread
    global retcli_window
    retcli_window = window
    if adv_server != None:
        return
    _clear()
    _writeln("[63] Launching server subroutine...")
    root.joinpath("server-public").mkdir(exist_ok=True)
    root.joinpath("server-private").mkdir(exist_ok=True)
    root.joinpath("server-private").joinpath("qBittorrent").mkdir(exist_ok=True)
    root.joinpath("server-private").joinpath("torrent_cache").mkdir(exist_ok=True)
    root.joinpath("server-private").joinpath("qBittorrent").joinpath("config").mkdir(exist_ok=True)
    patch_qbt_config(root.joinpath("server-private").joinpath("qBittorrent").joinpath("config").joinpath("qBittorrent.conf"))
    patch_qbt_config(root.joinpath("server-private").joinpath("qBittorrent").joinpath("config").joinpath("qBittorrent.ini"))
    _writeln("[63] Launching qBittorrent...")
    subprocess.Popen(
        [
            find_qbt(),
            f"--profile={root.joinpath("server-private").absolute()}",
        ],
        cwd=root,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True
    )
    time.sleep(1)
    _writeln("[63] Launching advertiser thread...")
    adv_server = make_thread(theAdvertiser, [window])
    adv_server.daemon = True
    adv_server.start()
    time.sleep(0.15)
    _writeln("[63] Launching receiver thread...")
    receive_thread = make_thread(theReceiver, [])
    receive_thread.daemon = True
    receive_thread.start()
    time.sleep(0.15)
    _writeln("[63] Launching torrent tracker thread...")
    http_server = make_thread(hServerFn, [])
    http_server.daemon = True
    http_server.start()
    time.sleep(0.15)
    _writeln("[63] Launching TUI...")
    cli_loop = make_thread(tui_loop, [])
    cli_loop.daemon = True
    time.sleep(0.15)
    cli_loop.start()