from lib.patches.base_patch import BasePatch
import os
import shutil
from lib.utils import root


class CleanupPatch(BasePatch):
    def patch_impl(self, search_dir, global_conf, game_conf) -> bool:
        try:
            if root.joinpath(".eosr").joinpath("traces").exists():
                shutil.rmtree(root.joinpath(".eosr").joinpath("traces"))
                print("Wiped EOSR traces folder")
        except:
            pass
        JT = 0

        junklogs = list(search_dir.rglob("STEAM_LOG*.log")) + list(
            search_dir.rglob("eosr_mesh_debug.log")
        )
        for junklog in junklogs:
            try:
                os.remove(junklog)
            except:
                pass
            JT += 1
        junkcrashes = list(search_dir.rglob("EMU_CRASHES.txt")) + list(
            search_dir.rglob("crash*.dmp")
        )
        for junkcrash in junkcrashes:
            try:
                os.remove(junkcrash)
            except:
                pass
            JT += 1
        print(f"Cleared {JT} junk logs/traces/dump files")
        return True
