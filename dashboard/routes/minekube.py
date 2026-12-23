"""The name in the Minekube address of a server. How it works is in ../minekube.py."""

from fastapi import APIRouter, Request

from .. import minekube
from ..cubby import Cubby
from ..errors import ApiError
from ..server_settings import clean_minekube_name
from .body import read_json


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.post("/api/mc/servers/{server_id}/minekube")
    async def use_name(server_id: str, request: Request):
        """{"name": "my-server"}. Saves it only when you can have it. Then it is yours, also before the server starts."""
        name = clean_minekube_name(str((await read_json(request)).get("name") or ""))
        config = await cubby.server(server_id)
        for id_, other in (await cubby.servers()).items():
            if id_ != server_id and other.get("address") == "minekube" and other.get("minekube_name") == name:
                raise ApiError(f"Your server {other['name']} has this name already", 409)

        # Asking takes the connection over, so not for the name that works now.
        works_now = ((await cubby.status.of(server_id, config)).get("join") or {}).get("minekube") == f"{name}.play.minekube.net"
        if not works_now:
            key = await minekube.key_for(cubby, server_id, config, name)
            answer = await minekube.ask_for_name(name, key)
            if answer == minekube.TAKEN:
                raise ApiError("This name belongs to someone else. Pick another one.", 409)
            if answer == minekube.NOT_ALLOWED:
                raise ApiError("Minekube does not allow this name. Pick another one.", 409)
            # Without an answer the server finds it out when it starts.
            if answer == minekube.YES:
                await minekube.remember(cubby, name, key)
            async with cubby.change_server(server_id) as config:
                config.update(minekube_name=name, minekube_key=key)
        return {"ok": True, "server": cubby.server_for_page(server_id, config)}

    return router
