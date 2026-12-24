"""The buttons Start, Stop and Restart, and the console."""

from fastapi import APIRouter, Request

from ..cubby import Cubby
from .body import read_json


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.post("/api/mc/servers/{server_id}/start")
    async def start(server_id: str):
        return await cubby.power.start(server_id)

    @router.post("/api/mc/servers/{server_id}/restart")
    async def restart(server_id: str):
        return await cubby.power.restart(server_id)

    @router.post("/api/mc/servers/{server_id}/more-time")
    async def more_time(server_id: str):
        return await cubby.power.more_time(server_id)

    @router.post("/api/mc/servers/{server_id}/stop")
    async def stop(server_id: str, request: Request):
        return await cubby.power.stop(server_id, force=bool((await read_json(request)).get("force")))

    @router.get("/api/mc/servers/{server_id}/log")
    async def log(server_id: str, since: int = 0, wait: int = 0):
        """The lines after `since`. With `wait` it answers when there is a new line, or after 20 s."""
        path = f"/api/log?since={since}"
        if wait:
            return await cubby.runs.pass_on(server_id, "GET", f"{path}&wait=1", timeout=26)
        return await cubby.runs.pass_on(server_id, "GET", path)

    @router.post("/api/mc/servers/{server_id}/cmd")
    async def command(server_id: str, request: Request):
        return await cubby.runs.pass_on(server_id, "POST", "/api/cmd", await read_json(request))

    return router
