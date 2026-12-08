from pathlib import Path
import json
from lib.patches.base_patch import BasePatch

class PatchBrokenAchievements(BasePatch):
    def patch_impl(self, search_dir, global_conf, game_conf) -> bool:
        print("Patching broken achievements.json...")
        paths = list(search_dir.rglob("achievements.json"))
        for path in paths:
            new = []
            alist = json.load(open(path, "r"))
            for a in alist:
                new = a
                if isinstance(a["displayName"], dict):
                    if "english" in a["displayName"]:
                        a["displayName"] = a["displayName"]["english"]
                    else:
                        a["displayName"] = "fallback display name"
                if isinstance(a["description"], dict):
                    if "english" in a["description"]:
                        a["description"] = a["description"]["english"]
                    else:
                        a["description"] = "fallback description"
                if not "name" in a:
                    a["name"] = a["displayName"]
            json.dump(new, open(path, "w"))
        return True