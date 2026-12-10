import shutil
import sys
import time
from pathlib import Path
import subprocess
from lib.utils import get_vk_icd_files, datenow, perfstage

sys.path.append(Path(__file__).resolve().parent.joinpath("lib"))  # fix imports
root = Path(__file__).resolve().parent

try:
    import webview
    import psutil
except Exception as e:
    print(e)
    cmd = "python"
    if shutil.which(cmd) == None:
        cmd = "python3"
    subprocess.run(
        [
            cmd,
            "-m",
            "pip",
            "install",
            "--trusted-host",
            "pypi.org",
            "--trusted-host",
            "files.pythonhosted.org",
            "pywebview",
            "psutil",
        ]
    )
    sys.exit(1)
perfstage("before imports")
import lib.zx_packaging as zx_packaging
import lib.zx_launching as zx_launching
import lib.zx_modding as zx_modding
import lib.zx_netsvc as zx_netsvc
import lib.settings.zx_settings as zx_settings
import lib.utils as utils
perfstage("imports")

window = None

class Interop:
    def get_library(self):
        return zx_packaging.get_games()

    def internal_update_library(self):
        zx_packaging.update_games_internal()

    def launch_async(self, configPath, overrideArgs):
        zx_launching.launch_game(configPath, root, overrideArgs)

    def close_async(self, config_obj):
        zx_launching.close_game(config_obj)

    def read_cfg(self):
        return zx_settings.read_cfg()

    def write_cfg(self, obj):
        return zx_settings.write_conf(obj)
    
    def get_mods(self):
        return zx_modding.get_modprofiles()

    def read_gameconf(self, cfgPath):
        return zx_settings.read_gameconf(cfgPath)
    
    def build_hashmap(self, cfgPath):
        return zx_netsvc.build_cwd_hashmap(cfgPath)
    
    def networking_supported(self):
        return zx_netsvc.networking_supported()
    
    def start_netsvc(self, port):
        return zx_netsvc.start_netsvc(port, window, root)
    
    def stop_netsvc(self):
        return zx_netsvc.stop_netsvc()
    
    def download(self, ip, port, path, destination):
        return zx_netsvc.download(ip, port, path, root.joinpath("server-public").joinpath(destination).absolute(), window)
    
    def fetch_text(self, ip, port, path):
        return zx_netsvc.fetch_text(ip, port, path)
    
    def write_gameconf(self, cfgPath, obj):
        return zx_settings.write_gameconf(cfgPath, obj)

    def generate_steam_id(self):
        return utils.mk_steam_uuid()

    def get_nics(self):
        return utils.get_nics()

    def get_vk_icd_files(self):
        return utils.get_vk_icd_files()

    def lanpatch(self, broadcastAddr):
        penguin = not sys.platform.startswith("win")
        if len(broadcastAddr) == 0 or penguin:
            return
        print(f"Running broadcast patch on: {broadcastAddr}")
        import ctypes
        import os

        target_dir = str(root) if "root" in locals() and root else os.getcwd()
        bat_relative_path = ".\\retconlib\\vlanpatch.bat"

        parameters = f'/c cd /d "{target_dir}" && "{bat_relative_path}" {broadcastAddr}'

        print(f"DEBUG: Target Dir: {target_dir}")
        print(f"DEBUG: Parameters: {parameters}")

        ctypes.windll.shell32.ShellExecuteW(
            None, "runas", "cmd.exe", parameters, target_dir, 1
        )

    def has_frida(self):
        try:
            import frida
            return True
        except:
            return False

def on_closed():
    k = zx_launching.config_pid_map.keys()
    for key in k:
        zx_launching.config_pid_map[key] = False
    zx_netsvc.stop_netsvc()
    time.sleep(1.0)
    print("Goodbye")
    
def on_closing():
    from lib.zx_netsvc import server
    if server is not None:
        window.evaluate_js(
            "alert('[!] retcon4 server is running');"
        )
        return False
    return True

window = webview.create_window("retcon4", "app.html", js_api=Interop(), frameless=False)
window.events.closed += on_closed
window.events.closing += on_closing
perfstage("WebView init")
webview.settings['OPEN_DEVTOOLS_IN_DEBUG'] = False
webview.start(debug=True, http_server=True)
