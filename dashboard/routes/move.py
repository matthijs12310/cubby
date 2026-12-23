"""The page Move: everything to another Modal account. How it works is in ../moving.py."""

import re

from fastapi import APIRouter, Request

from ..cubby import Cubby
from ..errors import ApiError
from .body import read_json


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.get("/api/move")
    async def status(request: Request):
        return await cubby.moving.status(request.headers["host"])

    @router.get("/api/move/size")
    async def size():
        return {"ok": True, "size": await cubby.moving.size()}

    @router.post("/api/move/code")
    async def make_code():
        return {"ok": True, "code": await cubby.moving.make_code()}

    @router.delete("/api/move/code")
    async def stop_sending():
        """Also after the move, to use this Cubby again."""
        await cubby.moving.stop_sending()
        return {"ok": True}

    @router.post("/api/move/look")
    async def look(request: Request):
        """{"code": "cubby-...", "origin": "https://..."}: the web address you use this Cubby on."""
        sent = await read_json(request)
        origin = str(sent.get("origin") or "")
        if not re.fullmatch(r"https://[A-Za-z0-9.-]{1,200}(:[0-9]{1,5})?", origin):
            raise ApiError("This only works when you open Cubby with https.")
        await cubby.moving.look(str(sent.get("code") or ""), origin)
        return await cubby.moving.status(request.headers["host"])

    @router.post("/api/move")
    async def start(request: Request):
        await cubby.moving.start()
        return await cubby.moving.status(request.headers["host"])

    @router.delete("/api/move")
    async def stop_receiving():
        await cubby.moving.stop_receiving()
        return {"ok": True}

    return router
