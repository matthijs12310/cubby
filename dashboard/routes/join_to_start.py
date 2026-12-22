"""Join to start: a small listener on Railway (railway/main.py) starts the server when someone joins it."""

import asyncio
import re
import secrets

from fastapi import APIRouter, Request

from ..cubby import Cubby
from ..errors import ApiError
from ..server_settings import PLAYER_NAME
from .body import read_json
from .friends_link import find_by_code, start_for_friend, what_friends_see
from .players import saved_names

CAN_SEND_PLAYERS_ON = [1, 20, 5]  # since this version a server can send a player to another address


async def what_listener_sees(cubby: Cubby, server_id: str, config: dict) -> dict:
    view = await what_friends_see(cubby, server_id, config)
    run = await cubby.runs.find(server_id) if view["status"] == "on" else None
    started_with_it = bool(run and (run.get("cfg") or {}).get("gate_token"))
    version = [int(number) for number in re.findall(r"\d+", str(view["version"]))]
    return {
        "ok": True,
        "name": view["name"],
        "status": view["status"],
        "address": view["address"],
        "transfer": started_with_it and version >= CAN_SEND_PLAYERS_ON,
        "online": len(view["players"]),
        "max_players": (config.get("props") or {}).get("max-players"),
    }


async def _may_start(cubby: Cubby, server_id: str, config: dict, player: str) -> bool:
    """The name is what the player's game says. The server itself checks the real account later."""
    who = config.get("gate_who") or "anyone"
    if who == "anyone":
        return True
    names = config.get("gate_names") or []
    if who == "whitelist":  # operators can always join a server with a whitelist
        whitelist, operators = await asyncio.gather(
            saved_names(cubby, server_id, "whitelist.json"), saved_names(cubby, server_id, "ops.json"))
        names = whitelist + operators
    return player.lower() in {name.lower() for name in names}


def _clean_changes(sent: dict) -> dict:
    changes: dict = {}
    if "who" in sent:
        if sent["who"] not in ("anyone", "whitelist", "custom"):
            raise ApiError("Bad choice")
        changes["gate_who"] = sent["who"]
    if "names" in sent:
        names = [name for name in re.split(r"[\s,;]+", str(sent["names"])[:4000]) if name]
        for name in names:
            if not PLAYER_NAME.fullmatch(name):
                raise ApiError(f"This is not a valid player name: {name[:20]}")
        changes["gate_names"] = list(dict.fromkeys(names))[:200]
    if "address" in sent:
        address = str(sent["address"] or "").strip()
        if address and not re.fullmatch(r"[A-Za-z0-9.-]{1,200}(:[0-9]{1,5})?", address):
            raise ApiError("This is not a valid address. It looks like name.proxy.rlwy.net:12345")
        changes["gate_address"] = address
    return changes


def make_router(cubby: Cubby) -> APIRouter:
    """The settings: on or off, who may start the server, and the Railway address to show."""
    router = APIRouter()

    @router.post("/api/mc/servers/{server_id}/gate")
    async def change(server_id: str, request: Request):
        sent = await read_json(request)
        changes = _clean_changes(sent)
        old: dict = {}
        async with cubby.change_server(server_id) as config:
            if sent.get("action") == "off":
                old = dict(config)
                config.pop("gate_service", None)
                config.pop("gate_token", None)
                config.pop("gate_address", None)
            else:
                config.update(changes)
                config.setdefault("gate_token", secrets.token_urlsafe(18))
        await cubby.railway.remove_listener(old)
        return {"ok": True, "server": cubby.server_for_page(server_id, config)}

    @router.get("/api/railway")
    async def is_connected():
        return {"ok": True, "connected": await cubby.railway.is_connected()}

    @router.delete("/api/railway")
    async def forget_key():
        await cubby.railway.forget_key()
        return {"ok": True}

    @router.post("/api/mc/servers/{server_id}/railway")
    async def put_on_railway(server_id: str, request: Request):
        """{"key": "..."} the first time. It makes the listener, and turns join to start on."""
        key = str((await read_json(request)).get("key") or "").strip()
        if key and not re.fullmatch(r"[A-Za-z0-9_.-]{20,200}", key):
            raise ApiError("This is not a Railway token.")
        config = await cubby.server(server_id)
        code = config.get("gate_token") or secrets.token_urlsafe(18)
        gate_url = f"https://{request.headers['host']}/api/gate/{code}"
        made = await cubby.railway.put_listener(server_id, config, gate_url, key)
        async with cubby.change_server(server_id) as config:
            config.update(made, gate_token=code)
        return {"ok": True, "server": cubby.server_for_page(server_id, config)}

    return router


def make_public_router(cubby: Cubby) -> APIRouter:
    """What the listener asks."""
    router = APIRouter()

    @router.get("/api/gate/{code}")
    async def show(code: str):
        server_id, config = await find_by_code(cubby, "gate_token", code)
        return {**await what_listener_sees(cubby, server_id, config), "icon": await cubby.pictures.for_minecraft(server_id, config)}

    @router.post("/api/gate/{code}")
    async def start(code: str, request: Request):
        server_id, config = await find_by_code(cubby, "gate_token", code)
        player = str((await read_json(request)).get("player") or "")
        if not PLAYER_NAME.fullmatch(player) or not await _may_start(cubby, server_id, config, player):
            raise ApiError("not allowed", 403)
        await start_for_friend(cubby, server_id)
        print(f"[mc] {server_id} started by joining: {player}", flush=True)
        return await what_listener_sees(cubby, server_id, config)

    return router
