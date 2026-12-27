"""Backups of a world, and the lists of backups and plugins of a server."""

import json
import re
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse, StreamingResponse

from servers import extras

from ..calls import result_of
from ..cubby import Cubby
from ..errors import ApiError, NoAnswer
from ..server_settings import kind_of
from .plugins import plugin_folder, remember_plugins

FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ +()-]{0,120}$")


def _check_zip_name(name: str) -> None:
    if not FILE_NAME.fullmatch(name) or not name.endswith(".zip"):
        raise ApiError("Bad file name")


def _file(entry) -> dict:
    return {"name": Path(entry.path).name, "size": entry.size, "mtime": entry.mtime}


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.get("/api/mc/servers/{server_id}/files")
    async def backups_and_plugins(server_id: str):
        backups = [_file(entry) for entry in await cubby.list_folder(f"/servers/{server_id}/backups")
                   if entry.path.endswith(".zip")]
        if kind_of(await cubby.server(server_id)) == "tmodloader":
            return {"ok": True, "backups": sorted(backups, key=lambda backup: backup["mtime"], reverse=True), "plugins": await workshop_mods(server_id)}
        plugins = [_file(entry) for entry in await cubby.list_folder(await plugin_folder(cubby, server_id))
                   if entry.path.endswith(".jar") and not Path(entry.path).name.startswith("cubby-")]  # those are in "extras"
        from_finder = await cubby.read(f"mc_plugins:{server_id}", {}) or {}
        for plugin in plugins:
            project = from_finder.get(plugin["name"], {})
            plugin.update({key: project.get(key) for key in ("id", "title", "version", "slug")})
        backups.sort(key=lambda backup: backup["mtime"], reverse=True)
        plugins.sort(key=lambda plugin: (plugin["title"] or plugin["name"]).lower())
        return {"ok": True, "backups": backups, "plugins": plugins, "extras": await added_by_cubby(server_id)}

    async def added_by_cubby(server_id: str) -> list[dict]:
        """The plugins that Cubby added at the last start. While the server is on, its state has those of now."""
        try:
            return json.loads(await cubby.read_file(f"/servers/{server_id}/{extras.FILE}"))
        except Exception:
            return []  # not started yet, or before Cubby 0.31.4

    async def workshop_mods(server_id: str) -> list[dict]:
        """The mods from Steam, and the .tmod files that you put there yourself."""
        folder = f"/servers/{server_id}/mods"
        try:
            from_steam = {mod["file"] for mod in json.loads(await cubby.read_file(f"{folder}/cubby.json")).values()}
        except Exception:
            from_steam = set()  # not started yet
        mods = [{"name": id_, "size": None, **mod} for id_, mod in (await cubby.read(f"mc_plugins:{server_id}", {}) or {}).items()]
        own = [_file(entry) for entry in await cubby.list_folder(folder) if entry.path.endswith(".tmod")]
        return sorted(mods, key=lambda mod: mod["title"].lower()) + [file for file in own if file["name"] not in from_steam]

    @router.post("/api/mc/servers/{server_id}/backup")
    async def make_backup(server_id: str):
        if await cubby.runs.find_working(server_id):
            return await cubby.runs.pass_on(server_id, "POST", "/api/backup", {"label": "manual"})
        await cubby.server(server_id)
        call = await cubby.modal.world_tool.spawn.aio(server_id, "", "backup")
        await cubby.state.put(f"mc_backup:{server_id}", {"call_id": call.object_id, "percent": 1})
        return {"ok": True, "note": "Backup started"}

    @router.get("/api/mc/servers/{server_id}/backup")
    async def backup_progress(server_id: str):
        """How far a backup is. {"percent": None}: no backup is being made."""
        job = await cubby.read(f"mc_backup:{server_id}")
        if isinstance(job, dict) and job.get("call_id"):
            return await progress_of_world_tool(server_id, job["call_id"])
        run = await cubby.runs.find(server_id)
        if run:
            try:
                status = (await cubby.runs.call(run, "GET", "/api/state", timeout=4.0)).json()
                backup = status.get("backup")
                percent = backup if isinstance(backup, int) else 1 if backup else None
                return {"ok": True, "percent": percent, "error": status.get("backup_error")}
            except Exception:
                pass
        return {"ok": True, "percent": None}

    async def progress_of_world_tool(server_id: str, call_id: str) -> dict:
        """The server is off, so a function on Modal makes the backup."""
        try:
            result = await result_of(call_id) or {}
        except (TimeoutError, NoAnswer):  # NoAnswer: Modal does not answer now. The backup goes on.
            told = await cubby.read(f"mc_backup_at:{server_id}")
            is_this_one = isinstance(told, dict) and told.get("call_id") == call_id
            return {"ok": True, "percent": told["percent"] if is_this_one else 1}
        except Exception as error:
            result = {"ok": False, "error": str(error)[:200] or "The backup failed."}
        await cubby.clear_keys(server_id, "mc_backup", "mc_backup_at")
        return {"ok": True, "percent": None, "error": None if result.get("ok") else result.get("error")}

    @router.get("/api/mc/servers/{server_id}/backups/{name}")
    async def download_backup(server_id: str, name: str):
        _check_zip_name(name)
        if name not in await cubby.file_names(f"/servers/{server_id}/backups"):
            raise ApiError("Backup not found", 404)
        return StreamingResponse(
            cubby.volume.read_file.aio(f"/servers/{server_id}/backups/{name}"),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="{server_id}_{name}"'},
        )

    @router.post("/api/mc/servers/{server_id}/backups/{name}/restore")
    async def restore_backup(server_id: str, name: str):
        _check_zip_name(name)
        async with cubby.restoring(server_id):
            result = await cubby.modal.world_tool.remote.aio(server_id, name, "restore")
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    @router.delete("/api/mc/servers/{server_id}/{what}/{name}")
    async def delete_file(server_id: str, what: str, name: str):
        """One backup or one plugin."""
        if what not in ("backups", "plugins") or not FILE_NAME.fullmatch(name):
            raise ApiError("Bad file name")
        if what == "plugins" and name in (await cubby.read(f"mc_plugins:{server_id}", {}) or {}) and name.isdigit():
            await remember_plugins(cubby, server_id, remove=[name])  # the next start deletes the file
            return {"ok": True}
        folder = f"/servers/{server_id}/backups" if what == "backups" else await plugin_folder(cubby, server_id)
        try:
            await cubby.volume.remove_file.aio(f"{folder}/{name}")
        except Exception as error:
            raise ApiError(f"Could not delete: {str(error)[:120]}", 404) from error
        if what == "plugins":
            await remember_plugins(cubby, server_id, remove=[name])
        return {"ok": True}

    return router
