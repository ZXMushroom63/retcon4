from pathlib import Path
import json
import os
from lib.utils import flatten, make_tags, mk_tags_operator, find_cwd_appid
from lib.settings.zx_settings import create_default_gameconf, fixup_gameconf

new_games = set()

ignorelist = ["UnityCrashHandler64", "UnityCrashHandler"] #we pick the largest .exe in the game folder
readDir = Path(".")

def update_games_internal():
    files = flatten(map(lambda x: readDir.rglob(x), ["steam_api.dll", "steam_api64.dll", "GameAssembly.dll", "Assembly-CSharp.dll", "force_retcon_register.txt"]))

    matches = set()

    for file in files:
        if "retconlib" in str(file):
            continue
        parts = file.parts
        cwd = Path(parts[0])
        found_match = False
        for part in parts[1:]:
            if len(list(cwd.glob("*.exe"))) > 0:
                found_match = True
                break
            cwd = cwd.joinpath(part)
        if found_match:
            matches.add(cwd)

    for match in matches:
        targets = list(match.glob("*.exe"))
        filtered = []
        targets.sort(key=lambda x: os.path.getsize(x), reverse=True)
        for targ in targets:
            if not targ.stem in ignorelist:
                filtered.append(targ)
        if len(filtered) > 0:
            new_games.add(filtered[0])
            
    photonFiles = filter(lambda unit: not "bin_Win32" in str(unit), flatten(map(lambda x: readDir.rglob(x), ["PhotonSocketServer.exe"])))
    new_games.update(photonFiles)
            
    for game in new_games:
        cwd = game.parent
        if cwd.joinpath("reclick.json").exists():
            continue
        appid = find_cwd_appid(cwd)
        with open(cwd.joinpath("reclick.json"), "w") as f:
            print(f"Rewrote config for: {game}")
            f.write(json.dumps(fixup_gameconf({
                "Name": game.name.replace(".exe", ""),
                "GamePath": str(game.relative_to(cwd)),
                "AppID": appid,
                "Tags": make_tags(mk_tags_operator(cwd, appid))
            }, game), indent=2))
# add a UI hint that more games have been added if autodetect finishes after this is called

def get_games():
    files = list(readDir.rglob("reclick.json"))
    
    gamePathMap = {}
    for f in files:
        handle = open(f, "r")
        handle.close()
        
        try:
            obj = json.load(open(f, "r"))
            if not f.parent.joinpath(Path(obj["GamePath"])).exists():
                f.unlink(True)
                print(f"Failed to find executable {f}")
            gamePathMap[str(f)] = f.parent.joinpath(Path(obj["GamePath"]))
        except Exception as e:
            print(f"Failed to process {f}: {e}")
            f.unlink(True)
    out = {}
    for f in files:
        if not f.exists():
            continue
        obj = json.load(open(f, "r"))
        obj = fixup_gameconf(obj, gamePathMap[str(f)].absolute())
        out[str(f)] = obj
        json.dump(obj, open(f, "w"), indent=2)
    return out