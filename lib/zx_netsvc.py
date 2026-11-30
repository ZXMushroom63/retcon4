from pathlib import Path
import hashlib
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
        hashmap[str(match.relative_to(cwd))] = hsh
    return hashmap