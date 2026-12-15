from pathlib import Path
import os
import shutil
from lib.patches.base_patch import BasePatch
from lib.zx_modding import get_modprofiles

class GaleProfileApplyPatch(BasePatch):
    def _safe_is_symlink(self, path: Path) -> bool:
        try:
            return path.is_symlink()
        except OSError:
            return False

    def _safe_lstat(self, path: Path):
        try:
            return path.lstat()
        except OSError:
            return None

    def _link_or_copy(self, src: Path, dst: Path) -> None:
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)

    def patch_impl(self, search_dir, global_conf, game_conf) -> bool:
        root_dir = Path(search_dir)
        if not root_dir.exists():
            print(f"Search directory does not exist: {root_dir}")
            return False

        for dirpath, _, filenames in os.walk(root_dir, followlinks=False):
            current_dir = Path(dirpath)
            for filename in filenames:
                filepath = current_dir / filename
                if self._safe_is_symlink(filepath):
                    continue
                stat_info = self._safe_lstat(filepath)
                if stat_info is not None and stat_info.st_nlink > 1:
                    try:
                        filepath.chmod(stat_info.st_mode | 0o200)
                        filepath.unlink()
                    except OSError as exc:
                        print(f"Failed to remove hardlinked file {filepath}: {exc}")

        marker_dirs: set[Path] = set()
        for marker in list(root_dir.rglob("retcon_hardlink")):
            if marker.is_file() or self._safe_is_symlink(marker):
                marker_dirs.add(marker.parent)
                try:
                    os.chmod(marker, 0o666)
                    marker.unlink()
                except OSError as exc:
                    print(f"Failed to remove marker {marker}: {exc}")

        for dirpath, dirnames, filenames in os.walk(root_dir, topdown=False, followlinks=False):
            current_dir = Path(dirpath)
            if current_dir == root_dir:
                continue
            if current_dir in marker_dirs and not dirnames and not filenames:
                try:
                    current_dir.rmdir()
                except OSError:
                    pass

        profile_id = game_conf["Settings"]["GaleProfile"]
        if profile_id == "None":
            return True

        app_id = str(game_conf["AppID"])
        profilesdb = get_modprofiles()
        if app_id not in profilesdb:
            print(f"Profile id {profile_id} not found on {app_id}")
            return True

        profile_wrapper = profilesdb[app_id]
        container_path = Path(profile_wrapper["container"]) / profile_id
        if not container_path.exists():
            print(f"Profile id {profile_id} not found on {app_id}")
            return True

        mod_entries = list(container_path.rglob("*"))

        for modfile in mod_entries:
            rel_path = modfile.relative_to(container_path)
            target_path = root_dir / rel_path
            target_dir = target_path if modfile.is_dir() else target_path.parent

            try:
                target_dir.mkdir(parents=True, exist_ok=True)
                marker_path = target_dir / "retcon_hardlink"
                if not marker_path.exists():
                    marker_path.touch()
            except OSError as exc:
                print(f"Failed to prepare directory {target_dir}: {exc}")

        for modfile in mod_entries:
            if not modfile.is_file():
                continue

            rel_path = modfile.relative_to(container_path)
            end_position = root_dir / rel_path

            if end_position.exists() or self._safe_is_symlink(end_position):
                continue

            try:
                self._link_or_copy(modfile, end_position)
            except OSError as exc:
                print(f"Failed to apply mod file {rel_path}: {exc}")

        return True