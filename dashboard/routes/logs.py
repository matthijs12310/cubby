"""The saved logs of a server, one for each run. servers/run_log.py writes them."""

import re
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import PlainTextResponse

from ..cubby import Cubby
from ..errors import ApiError

LOG_NAME = re.compile(r"(\d{9,11})(-error)?")
MOST_TO_SHOW = 1 << 20  # bytes. A download has all of it


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.get("/api/mc/servers/{server_id}/logs")
    async def list_logs(server_id: str):
        await cubby.server(server_id, recent=True)
        logs = []
        for entry in await cubby.list_folder(f"/logs/{server_id}"):
            name = Path(entry.path).stem
            if found := LOG_NAME.fullmatch(name):
                logs.append({"name": name, "start": int(found[1]), "end": entry.mtime, "went_wrong": bool(found[2])})
        return {"ok": True, "logs": sorted(logs, key=lambda log: log["start"], reverse=True)}

    @router.get("/api/mc/servers/{server_id}/logs/{name}")
    async def read_log(server_id: str, name: str, download: int = 0):
        await cubby.server(server_id, recent=True)
        if not LOG_NAME.fullmatch(name):
            raise ApiError("Bad file name")
        try:
            log = await cubby.read_file(f"/logs/{server_id}/{name}.log")
        except Exception as error:
            raise ApiError("This log is gone.", 404) from error
        if download:
            headers = {"Content-Disposition": f'attachment; filename="{server_id}_{name}.log"'}
            return PlainTextResponse(log, headers=headers)
        if len(log) > MOST_TO_SHOW:
            log = log[-MOST_TO_SHOW:]
            log = log[log.find(b"\n") + 1:]
        return {"ok": True, "text": log.decode("utf-8", "replace")}

    return router
