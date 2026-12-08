import shutil
from lib.patches.base_patch import BasePatch


class UpdateEmuPatch(BasePatch):
    def patch_impl(self, search_dir, global_conf, game_conf) -> bool:
        if not global_conf["ReplaceEmulators"]:
            return False
        EMU_DLLS = [
            "steam_api.dll",
            "steam_api64.dll",
            "steamclient.dll",
            "steamclient64.dll",
            "EOSSDK-Win64-Shipping.dll",
        ]

        CT = 0
        for DLL in EMU_DLLS:
            nodes = list(search_dir.rglob(DLL))
            for node in nodes:
                strNode = str(node)

                if "retconlib" in strNode:
                    continue

                shutil.copy("./retconlib/" + DLL, strNode)
                CT += 1
        return True
