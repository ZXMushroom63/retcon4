from lib.patches.base_patch import BasePatch
import base64
from pathlib import Path

class RenderPfp(BasePatch):
    def patch_impl(self, search_dir, global_conf, game_conf) -> bool:
        if not global_conf["ProfilePicture"].strip().startswith("data:image/jpeg;base64,"):
            return False
        b64 = global_conf["ProfilePicture"].strip().removeprefix("data:image/jpeg;base64,")
        buffer = None
        try:
            buffer = base64.b64decode(b64, validate=True)
        except:
            return False
        if not buffer.startswith(b"\xff\xd8\xff"):
            print("RenderPfp: invalid jpeg buffer")
            return False
        
        profile_pictures = list(search_dir.rglob("account_avatar.jpg"))
        for pfp in profile_pictures:
            pfp.write_bytes(buffer)
        
        return True
