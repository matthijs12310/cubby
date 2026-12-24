"""The plugin finder: search on Modrinth, install, update, and upload your own file.

The mods of tModLoader are on the Steam Workshop. The server downloads those itself when it starts, so here is only a list of them."""

import asyncio
import re
import tempfile
import time

import httpx
from fastapi import APIRouter, Request

from servers import plugins as modrinth
from servers import mod_needs, software, workshop

from ..cubby import Cubby
from ..errors import ApiError
from ..server_settings import kind_of
from .body import TooLarge, read_json, save_upload

FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ +()-]{0,120}$")
MAX_JAR = 64 * 1024 * 1024
MAX_UPDATES = 50
MOST_AT_ONCE = 20


async def plugin_folder(cubby: Cubby, server_id: str) -> str:
    """Fabric and NeoForge have mods, the others plugins."""
    kind = kind_of((await cubby.servers()).get(server_id) or {})
    return f"/servers/{server_id}/{software.KINDS[kind]['folder'] or 'plugins'}"


async def remember_plugins(cubby: Cubby, server_id: str, add: dict | None = None, remove: list | None = None) -> None:
    """Saves which file came from which Modrinth project: {file name: project}."""
    async with cubby.lock:
        projects = dict(await cubby.read(f"mc_plugins:{server_id}", {}) or {})
        for name in remove or []:
            projects.pop(name, None)
        projects.update(add or {})
        await cubby.state.put(f"mc_plugins:{server_id}", projects)
    await files_changed(cubby, server_id)


async def files_changed(cubby: Cubby, server_id: str) -> None:
    """A running server only sees this after a restart, and the page says so (changed_settings() in server_status.py)."""
    async with cubby.change_server(server_id) as config:
        config["plugins_at"] = time.time()


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    async def ask_modrinth(server_id: str, work) -> dict:
        """Runs work(client, version, kind), and turns problems into a text for the page."""
        config = await cubby.server(server_id)
        kind = kind_of(config)
        is_steam = kind == "tmodloader"
        if not is_steam and not software.KINDS[kind]["loaders"]:
            raise ApiError("This kind of server has no plugins.")
        try:
            async with modrinth.client() as client:
                version = await cubby.versions.of_next_start(server_id, config)
                return {"ok": True, **await work(client, version, kind)}
        except modrinth.PluginError as error:
            raise ApiError(str(error)) from error
        except httpx.HTTPError as error:
            raise ApiError(f"{'Steam' if is_steam else 'Modrinth'} is not answering ({type(error).__name__}). Try again.", 502) from error

    async def installed(server_id: str) -> dict:
        """{file name: project} of the plugins from the finder that are really there."""
        projects = await cubby.read(f"mc_plugins:{server_id}", {}) or {}
        files = await cubby.file_names(await plugin_folder(cubby, server_id))
        return {name: project for name, project in projects.items() if name in files}

    @router.get("/api/mc/servers/{server_id}/plugins/search")
    async def search(server_id: str, q: str = ""):
        async def work(client, version, kind):
            if kind == "tmodloader":
                return {"version": version, "results": await workshop.search(client, q.strip())}
            return {"version": version, "results": await modrinth.search(client, q.strip(), version, kind)}

        return await ask_modrinth(server_id, work)

    @router.get("/api/mc/servers/{server_id}/plugins/updates")
    async def updates(server_id: str):
        async def work(client, version, kind):
            async def look(file: str, project: dict) -> dict:
                best = await modrinth.best_version(client, project["id"], version, kind)
                return {
                    "file": file, "id": project["id"], "title": project["title"],
                    "new": best["version_number"] if best else None,
                    "update": bool(best and best["id"] != project["version_id"]),
                }

            projects = list((await installed(server_id)).items())[:MAX_UPDATES]
            return {"version": version, "plugins": await asyncio.gather(*[look(file, project) for file, project in projects])}

        return await ask_modrinth(server_id, work)

    @router.post("/api/mc/servers/{server_id}/plugins/install")
    async def install(server_id: str, request: Request):
        """Installs or updates one plugin, with the plugins that it needs."""
        project_id = str((await read_json(request)).get("id") or "")

        async def work(client, version, kind):
            if kind == "tmodloader":
                have = await cubby.read(f"mc_plugins:{server_id}", {}) or {}
                if len(have) >= workshop.MOST_MODS:
                    raise ApiError(f"You can have up to {workshop.MOST_MODS} mods.")
                mods = await workshop.plan(client, project_id, set(have))
                await remember_plugins(cubby, server_id, add={mod["id"]: mod for mod in mods})
                return {"installed": [mod["title"] for mod in mods]}
            have = {project["id"] for project in (await installed(server_id)).values()}
            plan = await modrinth.plan(client, project_id, version, have, kind)
            missing = await put_on_server(server_id, client, version, kind, plan)
            return {"installed": [item["title"] for item in plan], "missing": sorted(missing)}

        return await ask_modrinth(server_id, work)

    async def put_on_server(server_id: str, client, version: str, kind: str, plan: list[dict], needs: set[str] = frozenset()) -> set[str]:
        """Downloads `plan`, and the mods that those or `needs` ask for (they come in `plan` too), and puts them in the
        folder of the server. Gives the ids of the mods that can't be found."""
        before = await installed(server_id)
        folder = await plugin_folder(cubby, server_id)
        with tempfile.TemporaryDirectory() as temp:
            missing = await download_all(client, version, kind, plan, set(needs), {project["id"] for project in before.values()}, temp)
            async with cubby.volume.batch_upload.aio(force=True) as upload:
                for number, item in enumerate(plan):
                    upload.put_file(f"{temp}/{number}.jar", f"{folder}/{item['file']}")

        new = {item["file"]: {key: item[key] for key in ("id", "slug", "title", "version", "version_id")} for item in plan}
        new_ids = {item["id"] for item in plan}
        replaced = [file for file, project in before.items() if project["id"] in new_ids and file not in new]
        for file in replaced:
            try:
                await cubby.volume.remove_file.aio(f"{folder}/{file}")
            except Exception:
                pass
        await remember_plugins(cubby, server_id, add=new, remove=replaced)
        return missing

    async def download_all(client, version: str, kind: str, plan: list[dict], wanted: set[str], have: set[str], folder: str) -> set[str]:
        """Makes 0.jar, 1.jar and so on. A mod can need others that Modrinth does not know about. `wanted`: the ids of mods."""
        mods, looked_for = set(), set()
        number = 0
        while True:
            for item in plan[number:]:
                with open(f"{folder}/{number}.jar", "wb") as file:
                    await modrinth.download(client, item, file)
                if software.KINDS[kind]["folder"] == "mods":
                    has, needs = await asyncio.to_thread(mod_needs.read, f"{folder}/{number}.jar", kind)
                    mods |= has
                    wanted |= needs
                number += 1
            for mod_id in sorted(wanted - mods - looked_for):
                looked_for.add(mod_id)
                found = await modrinth.find_mod(client, mod_id, version, kind) if len(plan) < MOST_AT_ONCE else None
                if found and found["id"] in have:  # it is installed
                    mods.add(mod_id)
                elif found:
                    known = have | {item["id"] for item in plan}
                    plan += [item for item in await modrinth.plan(client, found["id"], version, known, kind) if item["id"] not in known]
            if number == len(plan):
                return wanted - mods

    @router.put("/api/mc/servers/{server_id}/plugins/{name}")
    async def upload_jar(server_id: str, name: str, request: Request):
        """Your own plugin or mod. It works from the next start."""
        kind = kind_of(await cubby.server(server_id))
        ending, start = (".tmod", b"TMOD") if kind == "tmodloader" else (".jar", b"PK")  # a .jar is a zip file
        if not FILE_NAME.fullmatch(name) or not name.lower().endswith(ending):
            raise ApiError(f"Only {ending} files are allowed")
        with tempfile.NamedTemporaryFile(suffix=ending) as temp:
            try:
                size = await save_upload(request, temp, MAX_JAR)
            except TooLarge:
                raise ApiError("File is larger than 64 MB", 413) from None
            with open(temp.name, "rb") as file:
                if file.read(len(start)) != start:
                    raise ApiError(f"This is not a {ending} file")
            is_mod = ending == ".jar" and software.KINDS[kind]["folder"] == "mods"
            needs = (await asyncio.to_thread(mod_needs.read, temp.name, kind))[1] if is_mod else set()
            async with cubby.volume.batch_upload.aio(force=True) as upload:
                upload.put_file(temp.name, f"{await plugin_folder(cubby, server_id)}/{name}")
        await files_changed(cubby, server_id)
        if not needs:
            return {"ok": True, "size": size}

        async def add_needed(client, version, kind):
            plan = []
            missing = await put_on_server(server_id, client, version, kind, plan, needs)
            return {"size": size, "installed": [item["title"] for item in plan], "missing": sorted(missing)}

        return await ask_modrinth(server_id, add_needed)

    return router
