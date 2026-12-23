"""The Files page: everything on the Volume."""

import re
import tempfile
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse

from ..cubby import Cubby
from ..errors import ApiError
from .body import TooLarge, save_upload

MAX_FILE = 4 * 1024 ** 3
MAX_ITEMS = 2000
FOLDER = 2  # the type of a folder in Modal's list


def _clean_path(path: str) -> str:
    """The path without tricks in it. "" is the top folder."""
    parts = [part for part in path.split("/") if part]
    for part in parts:
        if part in (".", "..") or len(part) > 200 or re.search(r"[\x00-\x1f\\\x7f]", part):
            raise ApiError("Bad path")
    if len(parts) > 40:
        raise ApiError("Bad path")
    return "/".join(parts)


def _clean_file_path(path: str) -> str:
    path = _clean_path(path)
    if not path:
        raise ApiError("Bad path")
    return path


def _is_ours(path: str) -> bool:
    """What Cubby keeps for itself: the programs, and small notes in the folder of a server. Without them a server can
    break, so the page does not show them."""
    parts = path.split("/")
    if parts[0] != "servers":
        return parts[0] in ("jars", "bin")
    return len(parts) == 3 and parts[2].startswith((".mcg_", ".cubby"))


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    async def must_not_be_in_use(path: str) -> None:
        """A running server has its files open."""
        parts = path.split("/")
        if parts[0] != "servers" or len(parts) < 2:
            return
        server_id = parts[1]
        config = (await cubby.servers()).get(server_id)
        if config and await cubby.runs.find_working(server_id):
            raise ApiError(f"Stop {config['name']} first.", 409)

    @router.get("/api/files")
    async def list_files(path: str = ""):
        path = _clean_path(path)
        try:
            entries = await cubby.volume.listdir.aio(f"/{path}")
        except Exception:
            if path:
                raise ApiError("This folder is gone.", 404) from None
            return {"ok": True, "path": path, "items": []}  # a new Cubby has nothing yet
        items = [{"name": Path(entry.path).name, "dir": int(entry.type) == FOLDER, "size": entry.size, "mtime": entry.mtime}
                 for entry in entries if not _is_ours(f"{path}/{Path(entry.path).name}" if path else Path(entry.path).name)]
        items.sort(key=lambda item: (not item["dir"], item["name"].lower()))
        return {"ok": True, "path": path, "items": items[:MAX_ITEMS], "more": max(0, len(items) - MAX_ITEMS)}

    @router.get("/api/files/download")
    async def download(path: str = ""):
        path = _clean_file_path(path)
        chunks = cubby.volume.read_file.aio(f"/{path}")
        try:
            first = await anext(chunks, b"")  # so a wrong path gives an error and not an empty file
        except Exception:
            raise ApiError("This file is gone.", 404) from None

        async def content():
            yield first
            async for chunk in chunks:
                yield chunk

        file_name = quote(path.split("/")[-1])
        return StreamingResponse(content(), media_type="application/octet-stream",
                                 headers={"Content-Disposition": f"attachment; filename*=UTF-8''{file_name}"})

    @router.put("/api/files")
    async def upload_file(request: Request, path: str = ""):
        path = _clean_file_path(path)
        await must_not_be_in_use(path)
        with tempfile.NamedTemporaryFile() as temp:
            try:
                size = await save_upload(request, temp, MAX_FILE)
            except TooLarge:
                raise ApiError("File is larger than 4 GB", 413) from None
            async with cubby.volume.batch_upload.aio(force=True) as upload:
                upload.put_file(temp.name, f"/{path}")
        return {"ok": True, "size": size}

    @router.delete("/api/files")
    async def delete(path: str = ""):
        path = _clean_path(path)
        if path in ("", "servers"):
            raise ApiError("This folder has to stay.")
        if _is_ours(path):
            raise ApiError("Cubby needs this.")
        parts = path.split("/")
        if parts[0] == "servers" and len(parts) == 2 and parts[1] in await cubby.servers():
            raise ApiError("Delete this server in its settings.", 409)
        await must_not_be_in_use(path)
        try:
            await cubby.volume.remove_file.aio(f"/{path}", recursive=True)
        except Exception as error:
            raise ApiError(f"Not deleted: {str(error)[:120]}", 502) from error
        return {"ok": True}

    return router
