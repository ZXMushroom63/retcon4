import os
import sys
import random
from collections.abc import Iterable
import time
import psutil
import socket
import hashlib
from pathlib import Path
import threading
from typing import Any, Callable, Iterable

root = Path(__file__).resolve().parent.parent #utils.py -> lib -> retcon4

def make_thread(func: Callable[..., Any], args: Iterable[Any] = ()) -> threading.Thread:
    return threading.Thread(target=func, args=tuple(args))

def datenow():
    return int(time.time() * 1000)

def flatten1(nested_list):
    for item in nested_list:
        if isinstance(item, Iterable) and not isinstance(item, (str, bytes)):
            yield from flatten(item)
        else:
            yield item

def mk_new_user():
    USER = "RETCONPLAYER"
    for i in range(4):
        USER += str(random.randint(0, 9))
    return USER

def flatten(nested):
    return list(flatten1(nested))

def find_cwd_appid(cwd):
    appids = list(cwd.rglob("steam_appid.txt"))
    if len(appids) > 0:
        with open(appids[0], "r") as f:
            try:
                appid = int(f.read().strip())
                print(appid)
                return appid
            except:
                pass
    return 0

def make_tags(tags_dict):
    out = []
    for key in tags_dict:
        if tags_dict[key](None):
            out.append(key)
    out.sort()
    return out

def mk_steam_uuid():
    STEAMID = "76561198"
    for i in range(9):
        STEAMID += str(random.randint(0, 9))
    return STEAMID

def get_nics():
    out = {}
    interfaces = psutil.net_if_addrs()
    for interface_name, address_list in interfaces.items():
        out[interface_name] = []
        for addr in address_list:
            if addr.family == socket.AF_INET:
                out[interface_name].append(addr.address)
    return out

def b(x):
    return (x + 0x100) % 0x100

def get_broadcast_map():
    mapper = {}
    interfaces = psutil.net_if_addrs()
    for interface_name, address_list in interfaces.items():
        for addr in address_list:
            if addr.family == socket.AF_INET:
                if addr.broadcast != None:
                    mapper[addr.address] = addr.broadcast
                elif addr.netmask != None:
                    ip = addr.address
                    netmask = addr.netmask
                    ipBits = list(map(int, ip.split(".")))
                    maskBits = list(map(int, netmask.split(".")))
                    # why are bitwise operations signed???
                    broadcastBits = []
                    i = 0
                    for ipb in ipBits:
                        broadcastBits.append(b(b(ipb & maskBits[i]) | b(~maskBits[i])))
                        i+=1
                    broadcast = ".".join(list(map(str, broadcastBits)))
                    mapper[addr.address] = broadcast
    return mapper

def passthrough(x):
    return x

def verify_ipv4(x):
    ip = x.strip()
    parts = ip.split(".")
    if len(parts) != 4:
        return False
    try:
        for part in parts:
            segment = int(part)
            if segment > 255 or segment < 0:
                return False
    except:
        return False
    
    return True


VK_DIRECTORIES = { #last takes priority | unique'd by checksum
    "/usr/share/vulkan/icd.d/": "usr",
    "/etc/vulkan/icd.d/": "etc",
    "~/.local/share/vulkan/icd.d/": "~/.local",
    "/run/opengl-driver/share/vulkan/icd.d/": "nix"
}

def hash_path(pth):
    with open(pth, "r") as f:
        text = f.read()
        return hashlib.md5(text.encode("utf-8")).hexdigest()
    return "0"


vk_cache = None
def get_vk_icd_files():
    global vk_cache
    if vk_cache != None:
        return vk_cache
    if not sys.platform.startswith("linux"):
        return {"": "none"}
    icdMap = {}
    for pth in VK_DIRECTORIES.keys():
        directory = Path(pth).expanduser()
        if not directory.exists():
            continue
        matches = list(directory.glob("*.json"))
        for match in matches:
            hsh = hash_path(match)
            icdMap[hsh] = str(match.absolute())
    res = list(icdMap.values())
    res.sort()
    out = {"": "none"}
    for icd in res:
        name = str(icd)
        for base in VK_DIRECTORIES.keys():
            name = name.replace(base, VK_DIRECTORIES[base] + " - ")
        name = name.replace(".x86_64", "")
        name = name.removesuffix(".json")
        name = name.removesuffix("_icd")
        out[str(icd)] = name
    vk_cache = out
    return out

hardlink_support_level = None
def are_hardlinks_supported():
    global hardlink_support_level
    if hardlink_support_level != None:
        return hardlink_support_level
    path1 = root.joinpath("__TEMP_RTC_HARDLINKCHK1.txt")
    path2 = root.joinpath("__TEMP_RTC_HARDLINKCHK2.txt")
    try:
        path1.unlink()
    except:
        pass
    try:
        path2.unlink()
    except:
        pass
    with open(path1, "w") as f:
        f.write("_testdata")
    try:
        os.link(path1, path2)
    except:
        hardlink_support_level = False
        try:
            path1.unlink()
        except:
            pass
        return hardlink_support_level
    hardlink_support_level = path2.stat().st_nlink > 1
    try:
        path1.unlink()
    except:
        pass
    try:
        path2.unlink()
    except:
        pass
    return hardlink_support_level

last_stage = datenow()
def perfstage(name):
    return
    print(f"perf: {name} - {datenow() - last_stage}ms")
    
def mk_tags_operator(cwd, appid):
    return {
        "Positron": lambda _: cwd.joinpath("needs_photon_address.txt").exists(), #custom photon server patch
        "PhotonServerSettings": lambda _: len(list(cwd.joinpath("BepInEx").joinpath("config").rglob("uk.1a3.photonserversettings.cfg"))) > 0,
        "PUN": lambda _: len(list(cwd.rglob("PhotonNetwork.dll"))) > 0,
        "PUN2": lambda _: len(list(cwd.rglob("PhotonUnityNetworking.dll"))) > 0,
        "EOS": lambda _: len(list(cwd.rglob("EOSSDK-Win64-Shipping.dll"))) > 0,
        "BepInEx": lambda _: cwd.joinpath("BepInEx").exists(),
        "SteamAPI": lambda _: appid != 0,
        "Unity": lambda _: cwd.joinpath("UnityCrashHandler64.exe").exists() or cwd.joinpath("UnityCrashHandler.exe").exists()  or cwd.joinpath("UnityPlayer.dll").exists(),
        "IL2CPP": lambda _: len(list(cwd.rglob("il2cpp_data"))) > 0,
        "PhotonServer4": lambda _: cwd.joinpath("PhotonLicensing.dll").exists(),
        "PhotonServer5": lambda _: (not cwd.joinpath("PhotonLicensing.dll").exists()) and cwd.joinpath("PhotonHostRuntime.dll").exists(),
    }