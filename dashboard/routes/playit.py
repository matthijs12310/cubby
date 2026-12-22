"""The playit.gg buttons. The steps are in ../playit_setup.py."""

import httpx
from fastapi import APIRouter

from ..cubby import Cubby
from ..errors import ApiError


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    async def run(step, server_id: str) -> dict:
        config = await cubby.server(server_id)
        try:
            return {"ok": True, **await step(server_id, config)}
        except httpx.HTTPError as error:
            raise ApiError(f"playit.gg is not answering ({type(error).__name__}). Try again.", 502) from error

    @router.post("/api/mc/servers/{server_id}/playit/connect")
    async def connect(server_id: str):
        return await run(cubby.playit.connect, server_id)

    @router.post("/api/mc/servers/{server_id}/playit/check")
    async def check(server_id: str):
        return await run(cubby.playit.check, server_id)

    @router.post("/api/mc/servers/{server_id}/playit/cancel")
    async def cancel(server_id: str):
        return await run(cubby.playit.cancel, server_id)

    @router.post("/api/mc/servers/{server_id}/playit/disconnect")
    async def disconnect(server_id: str):
        return await run(cubby.playit.disconnect, server_id)

    return router
