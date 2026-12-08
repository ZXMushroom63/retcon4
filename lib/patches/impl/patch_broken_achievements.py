from pathlib import Path
import json
from lib.patches.base_patch import BasePatch

class PatchBrokenAchievements(BasePatch):
    def patch_impl(self, search_dir, global_conf, game_conf) -> bool:
        print("Patching broken achievements.json...")
        paths = list(search_dir.rglob("achievements.json"))
        for path in paths:
            if not path.parent.name == "steam_settings":
                continue
            new = []
            alist = json.load(open(path, "r", encoding="utf-8"))
            if not isinstance(alist, list):
                continue
            for a in alist:
                #print(f"+ patching achievement: {a["displayName"]}")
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
                new.append(a)
            json.dump(new, open(path, "w", encoding="utf-8"))
        return True