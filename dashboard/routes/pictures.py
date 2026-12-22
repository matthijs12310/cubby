"""The icon of a server ("icon") and the background of its friends page ("bg")."""

from fastapi import APIRouter, Request

from ..cubby import Cubby
from .body import read_json


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.get("/api/mc/servers/{server_id}/pic/{what}")
    async def show(server_id: str, what: str):
        return await cubby.pictures.answer(server_id, await cubby.server(server_id), what)

    @router.put("/api/mc/servers/{server_id}/pic/{what}")
    async def save(server_id: str, what: str, request: Request):
        config = await cubby.pictures.save(server_id, what, await read_json(request))
        return {"ok": True, "server": cubby.server_for_page(server_id, config)}

    return router
