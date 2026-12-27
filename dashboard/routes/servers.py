"""The list of Minecraft servers: show, make, change, reset and delete."""

import asyncio
import re
import secrets
import time

from fastapi import APIRouter, Request

from servers import pricing, software

from .. import minekube
from ..cubby import KEYS_OF_A_SERVER, Cubby
from ..errors import ApiError
from ..server_settings import EXTRA_MEMORY_MB, clean_config, kind_of
from .body import read_json

MAX_SERVERS = 20
WORLD_FOLDERS = {"world", "world_nether", "world_the_end"}
VERSION_FILE = ".mcg_version"  # the version of the world. Without it a new world may be of an older version.


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.get("/api/mc/servers")
    async def list_servers():
        servers = await cubby.servers(recent=True)
        kinds = sorted({kind_of(config) for config in servers.values()})
        statuses, latest, connections, moved_to, new_icon = await asyncio.gather(
            asyncio.gather(*[cubby.status.of(server_id, config) for server_id, config in servers.items()]),
            asyncio.gather(*[cubby.versions.latest(kind) for kind in kinds]),
            cubby.read_recent("mc_playit", {}),
            cubby.moving.moved_to(),
            cubby.moving.needs_new_icon(),
        )
        items = [{**cubby.server_for_page(server_id, config), "state": status}
                 for (server_id, config), status in zip(servers.items(), statuses)]
        items.sort(key=lambda server: server.get("created_at") or 0)
        return {
            "ok": True,
            "servers": items,
            "region": cubby.region,
            "moved_to": moved_to,
            "new_icon": new_icon,
            "playit": bool(connections) or any(config.get("playit_secret") for config in servers.values()),
            "latest": dict(zip(kinds, latest)),
            "pricing": {**pricing.mc_rates(cubby.region), "overhead_mb": EXTRA_MEMORY_MB},
        }

    @router.get("/api/mc/versions")
    async def list_versions(kind: str = "paper"):
        if kind not in software.KINDS:
            raise ApiError("Unknown kind")
        try:
            versions = await cubby.versions.all(kind)
            return {
                "ok": True,
                "versions": versions,
                "latest": await cubby.versions.latest(kind),
                "experimental": await cubby.versions.experimental(kind, versions),
            }
        except Exception as error:
            raise ApiError(f"The version list can't be loaded: {str(error)[:120]}", 502) from error

    @router.post("/api/mc/servers")
    async def create(request: Request):
        sent = await read_json(request)
        async with cubby.lock:
            servers = await cubby.servers_to_change()
            if len(servers) >= MAX_SERVERS:
                raise ApiError(f"You can have up to {MAX_SERVERS} servers.")
            name = re.sub(r"[^a-z0-9]+", "-", str(sent.get("name") or "server").lower()).strip("-")[:20] or "server"
            server_id = name
            while server_id in servers or await cubby.list_folder(f"/servers/{server_id}"):  # also no old folder
                server_id = f"{name}-{secrets.token_hex(2)}"
            await cubby.clear_keys(server_id, *KEYS_OF_A_SERVER)
            config = clean_config(sent)
            config["created_at"] = time.time()
            servers[server_id] = config
            await cubby.state.put("mc_servers", servers)
        return {"ok": True, "id": server_id, "server": cubby.server_for_page(server_id, config)}

    @router.patch("/api/mc/servers/{server_id}")
    async def change(server_id: str, request: Request):
        sent = await read_json(request)
        now = (await cubby.servers()).get(server_id)
        if now and not now.get("draft") and sent.get("kind") in software.KINDS and sent["kind"] != kind_of(now):
            await check_new_kind(server_id, now, sent)
        async with cubby.change_server(server_id) as config:
            changed = clean_config(sent, config)
            config.clear()
            config.update(changed)
        if "backup_hours" in sent:
            cubby.in_background(tell_backup_hours(server_id, config["backup_hours"]))
        return {"ok": True, "server": cubby.server_for_page(server_id, config)}

    async def tell_backup_hours(server_id: str, hours: int) -> None:
        """The running server uses it at once."""
        run = await cubby.runs.find(server_id)
        if run:
            await cubby.power.remember_settings(server_id, run, {"backup_hours": hours})
            try:
                await cubby.runs.call(run, "POST", "/api/backup-hours", {"hours": hours})
            except Exception:
                pass  # it is just starting or stopping. Then the next start knows it.

    async def check_new_kind(server_id: str, now: dict, sent: dict) -> None:
        """Can the world of this server go to another kind? A world can not go back to an older version."""
        name = software.KINDS[sent["kind"]]["name"]
        try:
            versions, world = await asyncio.gather(cubby.versions.all(sent["kind"]), cubby.versions.of_world(server_id))
        except Exception as error:
            raise ApiError(f"The versions of {name} can't be loaded: {str(error)[:120]}", 502) from error
        if world and software.vtuple(versions[0]) < software.vtuple(world):
            raise ApiError(f"{name} is not made for Minecraft {world} yet.")
        if now["version"] not in versions:
            sent["version"] = "latest"

    @router.get("/api/mc/servers/{server_id}/reset")
    async def can_reset(server_id: str):
        """Is there a world, and is there anything else than backups? If not, there is nothing to delete."""
        await cubby.server(server_id, recent=True)
        names = await cubby.file_names(f"/servers/{server_id}")
        return {"ok": True, "world": bool(names & WORLD_FOLDERS), "all": bool(names - {"backups"})}

    @router.post("/api/mc/servers/{server_id}/reset")
    async def reset(server_id: str, request: Request):
        """{"what": "world"}: the next start makes a new world.
        {"what": "all"}: like a new server, with the same settings and address. The backups stay."""
        what = (await read_json(request)).get("what")
        if what not in ("world", "all"):
            raise ApiError("Bad request")
        await minekube.remember_key_of(cubby, server_id)
        async with cubby.lock:
            await must_be_off(server_id, await cubby.servers())
            names = await cubby.file_names(f"/servers/{server_id}")
            await delete_files(server_id, names & {*WORLD_FOLDERS, VERSION_FILE} if what == "world" else names - {"backups"})
            if what == "all":
                await cubby.clear_keys(server_id, "mc_plugins")
                await delete_logs(server_id)
        return {"ok": True}

    @router.delete("/api/mc/servers/{server_id}")
    async def delete(server_id: str):
        await cubby.playit.connections()  # keeps the connection and the address of this server for another one
        await minekube.remember_key_of(cubby, server_id)
        async with cubby.lock:
            servers = await cubby.servers_to_change()
            await must_be_off(server_id, servers)
            folder = f"/servers/{server_id}"
            await delete_files(server_id, await cubby.file_names(folder))
            try:
                await cubby.volume.remove_file.aio(folder, recursive=True)
            except Exception:
                pass  # never started: there is no folder
            await delete_logs(server_id)
            config = servers.pop(server_id)
            await cubby.state.put("mc_servers", servers)
            await cubby.clear_keys(server_id, *KEYS_OF_A_SERVER)
            cubby.pictures.forget(server_id)
            cubby.runs.stopping.pop(server_id, None)
        await cubby.railway.remove_listener(config)
        return {"ok": True}

    async def must_be_off(server_id: str, servers: dict) -> None:
        if server_id not in servers:
            raise ApiError("Server not found", 404)
        cubby.must_not_restore(server_id)
        if await cubby.runs.find_working(server_id):
            raise ApiError("Stop the server first.", 409)

    async def delete_logs(server_id: str) -> None:
        try:
            await cubby.volume.remove_file.aio(f"/logs/{server_id}", recursive=True)
        except Exception:
            pass  # there are none

    async def delete_files(server_id: str, names: set[str]) -> None:
        """Deletes these files and folders, and checks that they are really gone."""
        folder = f"/servers/{server_id}"
        for _ in range(3):
            if not names:
                return
            await asyncio.gather(*[cubby.volume.remove_file.aio(f"{folder}/{name}", recursive=True) for name in names],
                                 return_exceptions=True)
            names = names & await cubby.file_names(folder)
        if names:
            raise ApiError(f"Could not delete: {', '.join(sorted(names)[:3])}. Try again.", 502)

    return router
