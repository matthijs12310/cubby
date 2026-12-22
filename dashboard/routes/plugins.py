"""The plugin finder: search on Modrinth, install, update, and upload your own .jar file."""

import asyncio
import re
import tempfile

import httpx
from fastapi import APIRouter, Request

from servers import plugins as modrinth
from servers import software

from ..cubby import Cubby
from ..errors import ApiError
from ..server_settings import kind_of
from .body import TooLarge, read_json, save_upload

FILE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._ +()-]{0,120}$")
MAX_JAR = 64 * 1024 * 1024
MAX_UPDATES = 50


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


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    async def ask_modrinth(server_id: str, work) -> dict:
        """Runs work(client, version, kind), and turns problems into a text for the page."""
        config = await cubby.server(server_id)
        kind = kind_of(config)
        if not software.KINDS[kind]["loaders"]:
            raise ApiError("This kind of server has no plugins.")
        try:
            async with modrinth.client() as client:
                version = await cubby.versions.of_next_start(server_id, config)
                return {"ok": True, **await work(client, version, kind)}
        except modrinth.PluginError as error:
            raise ApiError(str(error)) from error
        except httpx.HTTPError as error:
            raise ApiError(f"Modrinth is not answering ({type(error).__name__}). Try again.", 502) from error

    async def installed(server_id: str) -> dict:
        """{file name: project} of the plugins from the finder that are really there."""
        projects = await cubby.read(f"mc_plugins:{server_id}", {}) or {}
        files = await cubby.file_names(await plugin_folder(cubby, server_id))
        return {name: project for name, project in projects.items() if name in files}

    @router.get("/api/mc/servers/{server_id}/plugins/search")
    async def search(server_id: str, q: str = ""):
        async def work(client, version, kind):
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
            before = await installed(server_id)
            folder = await plugin_folder(cubby, server_id)
            plan = await modrinth.plan(client, project_id, version, {project["id"] for project in before.values()}, kind)

            with tempfile.TemporaryDirectory() as temp:
                for number, item in enumerate(plan):
                    with open(f"{temp}/{number}.jar", "wb") as file:
                        await modrinth.download(client, item, file)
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
            return {"installed": [f"{item['title']} {item['version']}" for item in plan]}

        return await ask_modrinth(server_id, work)

    @router.put("/api/mc/servers/{server_id}/plugins/{name}")
    async def upload_jar(server_id: str, name: str, request: Request):
        """Your own plugin or mod. It works from the next start."""
        await cubby.server(server_id)
        if not FILE_NAME.fullmatch(name) or not name.lower().endswith(".jar"):
            raise ApiError("Only .jar plugin files are allowed")
        with tempfile.NamedTemporaryFile(suffix=".jar") as temp:
            try:
                size = await save_upload(request, temp, MAX_JAR)
            except TooLarge:
                raise ApiError("File is larger than 64 MB", 413) from None
            with open(temp.name, "rb") as file:
                if file.read(2) != b"PK":  # a .jar is a zip file
                    raise ApiError("This is not a .jar file")
            async with cubby.volume.batch_upload.aio(force=True) as upload:
                upload.put_file(temp.name, f"{await plugin_folder(cubby, server_id)}/{name}")
        return {"ok": True, "size": size}

    return router
