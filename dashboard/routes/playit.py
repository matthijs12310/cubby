"""The playit page, and the playit.gg step of a server. How it works is in ../playit_setup.py."""

import httpx
from fastapi import APIRouter, Request

from ..cubby import Cubby
from ..errors import ApiError
from .body import read_json


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    async def ask(work) -> dict:
        try:
            return {"ok": True, **(await work or {})}
        except httpx.HTTPError as error:
            raise ApiError(f"playit.gg is not answering ({type(error).__name__}). Try again.", 502) from error

    @router.get("/api/playit")
    async def overview():
        return await ask(cubby.playit.overview())

    @router.post("/api/playit/connect")
    async def connect():
        return await ask(cubby.playit.connect())

    @router.post("/api/playit/check")
    async def check():
        return await ask(cubby.playit.check_claim())

    @router.post("/api/playit/cancel")
    async def cancel():
        return await ask(cubby.playit.cancel())

    @router.put("/api/playit/api-key")
    async def save_api_key(request: Request):
        """{"key": "..."}"""
        return await ask(cubby.playit.save_api_key(str((await read_json(request)).get("key") or "").strip()))

    @router.delete("/api/playit/api-key")
    async def forget_api_key():
        return await ask(cubby.playit.forget_api_key())

    @router.delete("/api/playit/agents/{agent_id}")
    async def delete_agent(agent_id: str):
        return await ask(cubby.playit.delete_agent(agent_id))

    @router.delete("/api/playit/{connection_id}")
    async def remove(connection_id: str):
        return await ask(cubby.playit.remove(connection_id))

    @router.post("/api/playit/{connection_id}/addresses")
    async def add_address(connection_id: str, request: Request):
        """{"type": "minecraft-java"}"""
        sent = await read_json(request)
        return await ask(cubby.playit.add_address(connection_id, str(sent.get("type"))))

    @router.patch("/api/playit/{connection_id}/addresses/{address_id}")
    async def assign(connection_id: str, address_id: str, request: Request):
        """{"server": "my-server"}, or "" for nobody"""
        server_id = str((await read_json(request)).get("server") or "")
        return await ask(cubby.playit.assign(connection_id, address_id, server_id))

    @router.delete("/api/playit/{connection_id}/addresses/{address_id}")
    async def delete_address(connection_id: str, address_id: str):
        return await ask(cubby.playit.delete_address(connection_id, address_id))

    # ---- one server

    @router.post("/api/mc/servers/{server_id}/playit/connect")
    async def connect_server(server_id: str):
        """Gives the server an address. If playit.gg is not connected yet, that comes first."""
        config = await cubby.server(server_id)
        if not await cubby.playit.connections():
            await ask(cubby.playit.connect())
        return await ask(cubby.playit.check_server(server_id, config, try_again=True))

    @router.post("/api/mc/servers/{server_id}/playit/check")
    async def check_server(server_id: str):
        return await ask(cubby.playit.check_server(server_id, await cubby.server(server_id)))

    @router.post("/api/mc/servers/{server_id}/playit/cancel")
    async def cancel_server(server_id: str):
        return await ask(cubby.playit.cancel())

    return router
