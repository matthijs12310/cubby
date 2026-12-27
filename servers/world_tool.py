"""Work on the world of a server that is off: backup, restore and import. Runs in its own function on Modal."""

import re
import time
import zipfile
from pathlib import Path

import modal

from . import mc_import, playit
from .own_user import delete, is_real

WORLD_FOLDERS = ("world", "world_nether", "world_the_end")


def run(state_dict, volume, server_id: str, name: str, action: str) -> dict:
    """`name` is the backup to restore, or "<upload id>:<number of parts>" for an import, or the playit.gg connection."""
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,30}", server_id):
        return {"ok": False, "error": "bad server id"}
    config = (state_dict.get("mc_servers") or {}).get(server_id) or {}
    if action == "playit":
        return _say_hello_to_playit(state_dict, name)

    volume.reload()  # a warm machine still sees the files of its previous call
    folder = Path("/data/servers") / server_id
    if action == "backup":
        result = _backup(state_dict, server_id, folder)
    elif action == "restore":
        result = _restore(folder, name)
    elif action == "import":
        result = _import(volume, folder, name, config)
    else:
        return {"ok": False, "error": "unknown action"}
    volume.commit()
    return result


def _say_hello_to_playit(state_dict, connection_id: str) -> dict:
    """A short run of the playit program, see dashboard/playit_setup.py."""
    key = ((state_dict.get("mc_playit") or {}).get(connection_id) or {}).get("key")
    if not key:
        return {"ok": False}
    return playit.say_hello(key, lambda: state_dict.get(f"mc_playit_hello:{connection_id}"))


def _backup(state_dict, server_id: str, folder: Path) -> dict:
    worlds = [folder / name for name in WORLD_FOLDERS if (folder / name).exists()]
    if not worlds:
        return {"ok": False, "error": "No world yet. Start the server once first."}
    backups = folder / "backups"
    backups.mkdir(parents=True, exist_ok=True)
    backup = backups / (time.strftime("%Y-%m-%d_%H-%M-%S") + "_manual.zip")
    unfinished = backup.with_name(backup.name + ".part")

    files = [file for world in worlds for file in world.rglob("*") if is_real(file) and file.name != "session.lock"]
    total = sum(file.stat().st_size for file in files) or 1
    done, told_at = 0, 0.0
    with zipfile.ZipFile(unfinished, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as zip_file:
        for file in files:
            zip_file.write(file, file.relative_to(folder))
            done += file.stat().st_size
            if time.time() - told_at > 1:  # for the progress bar on the page
                told_at = time.time()
                percent = max(1, min(95, int(95 * done / total)))
                state_dict[f"mc_backup_at:{server_id}"] = {"call_id": modal.current_function_call_id(), "percent": percent}
    unfinished.replace(backup)
    return {"ok": True, "name": backup.name}


def _restore(folder: Path, name: str) -> dict:
    backup = folder / "backups" / name
    if "/" in name or not is_real(backup):
        return {"ok": False, "error": "Backup not found"}
    with zipfile.ZipFile(backup) as zip_file:
        names = zip_file.namelist()
        if not names or not all(_is_in_a_world(path) for path in names):
            return {"ok": False, "error": "This zip is not a world backup"}
        new, old = folder / ".restore-new", folder / ".restore-old"
        if old.exists():  # a restore that Modal stopped half way: this is the world from before it
            _put_back(old, folder)
        delete(new)
        try:
            zip_file.extractall(new)
        except Exception as error:  # damaged, or no room
            delete(new)
            return {"ok": False, "error": f"This backup can't be restored: {str(error)[:100]}. Your world did not change."}
    # The world of now goes away only when all of the backup is there.
    old.mkdir(exist_ok=True)
    try:
        for world in WORLD_FOLDERS:
            if (folder / world).exists() or (folder / world).is_symlink():
                (folder / world).rename(old / world)
        for world in new.iterdir():
            world.rename(folder / world.name)
    except OSError as error:
        _put_back(old, folder)
        delete(new)
        return {"ok": False, "error": f"The backup could not be restored: {str(error)[:100]}. Your world did not change."}
    delete(new)
    delete(old)
    return {"ok": True}


def _put_back(old: Path, folder: Path) -> None:
    for world in list(old.iterdir()):
        delete(folder / world.name)
        world.rename(folder / world.name)
    old.rmdir()


def _is_in_a_world(path: str) -> bool:
    parts = path.split("/")
    return parts[0] in WORLD_FOLDERS and ".." not in parts


def _import(volume, folder: Path, name: str, config: dict) -> dict:
    if not re.fullmatch(r"[0-9a-f]{16}:[0-9]{1,5}", name):
        return {"ok": False, "error": "bad upload id"}
    upload_id, _, parts = name.partition(":")
    has_split_worlds = (config.get("kind") or "paper") in ("paper", "purpur", "folia")
    return mc_import.run(folder, upload_id, int(parts), volume.reload, split=has_split_worlds)
