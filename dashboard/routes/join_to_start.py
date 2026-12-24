"""Join to start: a small listener on Railway (railway/main.py) starts the server when someone joins it."""

import asyncio
import re
import secrets
from html import escape

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse

from servers import software
from servers.mc_host import takes_players

from ..cubby import Cubby
from ..errors import ApiError
from ..railway import LISTENER_VERSION
from ..server_settings import PLAYER_NAME, kind_of
from .body import read_json
from .friends_link import find_by_code, start_for_friend, what_friends_see
from .players import saved_names, whitelist_of

ONE_ADDRESS = ("gate_service", "gate_address", "gate_token")  # what goes along when an address goes to another server
CAN_SEND_PLAYERS_ON = [1, 20, 5]  # since this version a server can send a player to another address


async def what_listener_sees(cubby: Cubby, server_id: str, config: dict) -> dict:
    view = await what_friends_see(cubby, server_id, config)
    run = await cubby.runs.find(server_id) if view["status"] == "on" else None
    started_with_it = bool(run) and takes_players(run.get("cfg") or {})
    version = [int(number) for number in re.findall(r"\d+", str(view["version"]))]
    return {
        "ok": True,
        "name": view["name"],
        "status": view["status"],
        "stopping": view["stopping"],
        "address": view["address"],
        "transfer": started_with_it and version >= CAN_SEND_PLAYERS_ON,
        "online": len(view["players"]),
        "max_players": (config.get("props") or {}).get("max-players"),
        "motd": (config.get("props") or {}).get("motd") or "",
    }


async def _may_start(cubby: Cubby, server_id: str, config: dict, player: str) -> bool:
    """The name is what the player's game says. The server itself checks the real account later."""
    who = config.get("gate_who") or "anyone"
    if who == "anyone":
        return True
    names = config.get("gate_names") or []
    if who == "whitelist":  # operators can always join a server with a whitelist
        whitelist, operators = await asyncio.gather(
            whitelist_of(cubby, server_id), saved_names(cubby, server_id, "ops.json"))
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


def _last_page(title: str, text: str, closes: bool = False) -> HTMLResponse:
    """The tab where you logged in with Railway."""
    script = "<script>window.close()</script>" if closes else ""
    return HTMLResponse(
        '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>{title}</title>"
        '<body style="display:grid;place-content:center;height:90vh;text-align:center;background:#121312;color:#a5aca3;'
        f'font:16px system-ui"><h1 style="margin:0;color:#e9ede7">{title}</h1><p>{escape(text)}</p>{script}')


async def connect_listener(cubby: Cubby, server_id: str, host: str) -> dict:
    """Makes the listener on Railway or repairs it, and turns join to start on. `host`: the address of this dashboard."""
    async with cubby.railway.lock:
        config = await cubby.server(server_id)
        code = config.get("gate_token") or secrets.token_urlsafe(18)
        made = await cubby.railway.put_listener(server_id, config, f"https://{host}/api/gate/{code}")
        async with cubby.change_server(server_id) as config:
            config.update(made, gate_token=code)
    return config


def is_listener_old(sent_name: str) -> bool:
    """The listener tells its version with every question, like "cubby-gate/2"."""
    number = re.fullmatch(r"cubby-gate(?:/(\d{1,4}))?", sent_name)
    return bool(number) and int(number[1] or 1) < LISTENER_VERSION


def can_have_address(config: dict) -> bool:
    return kind_of(config) != "bedrock" and kind_of(config) not in software.TERRARIA_KINDS


async def switch_address(cubby: Cubby, from_id: str, to_id: str) -> None:
    """The address of one server starts another one from now on. Does that one have an address too? Then they swap."""
    async with cubby.railway.lock, cubby.lock:  # a listener that is being made or repaired is saved first
        servers = await cubby.servers_to_change()
        if from_id not in servers or to_id not in servers:
            raise ApiError("Server not found", 404)
        old, new = servers[from_id], servers[to_id]
        if not old.get("gate_token") or not old.get("gate_address"):
            raise ApiError("This address is gone. Reload the page.", 404)
        if not can_have_address(new):
            raise ApiError("Only Minecraft Java servers can start by joining.")
        if from_id == to_id:
            return
        address = {name: old.pop(name) for name in ONE_ADDRESS if name in old}
        other = {name: new.pop(name) for name in ONE_ADDRESS if name in new}
        new.update(address)
        if other.get("gate_address"):
            old.update(other)
        if "gate_who" not in new and "gate_who" in old:  # an address for some players does not become one for everybody
            new.update({name: old[name] for name in ("gate_who", "gate_names") if name in old})
        await cubby.state.put("mc_servers", servers)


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
        return {"ok": True, **await cubby.railway.login_status()}

    @router.get("/api/railway/addresses")
    async def addresses():
        """Everything that the Railway page shows."""
        login = await cubby.railway.login_status()
        seen = await cubby.railway.look() if login["connected"] else {}
        if login["connected"] and not seen:
            login = await cubby.railway.login_status()  # look() found out that Railway does not know us any more
        status = seen.get("status")
        shown = [{
            "server": server_id, "address": config["gate_address"],
            # Without a service you made it yourself, with a terminal.
            "status": status.get(config["gate_service"], "stopped") if status is not None and config.get("gate_service") else "",
        } for server_id, config in (await cubby.servers()).items() if config.get("gate_token") and config.get("gate_address")]
        return {"ok": True, "connected": login["connected"], "addresses": shown, "used": seen.get("used", len(shown)),
                "places": seen.get("places", 3), "is_full": seen.get("is_full", False), "problem": seen.get("problem", "")}

    @router.patch("/api/railway/addresses/{server_id}")
    async def change_address(server_id: str, request: Request):
        """{"server": id}: the server that this address starts from now on. `server_id` has it now."""
        await switch_address(cubby, server_id, str((await read_json(request)).get("server") or ""))
        return {"ok": True}

    @router.delete("/api/railway")
    async def forget_key():
        await cubby.railway.log_out()
        return {"ok": True}

    @router.post("/api/railway/login")
    async def log_in(request: Request):
        """{"origin": "https://..."}: the web address you use Cubby on. Gives the page where you approve it."""
        origin = str((await read_json(request)).get("origin") or "")
        if not re.fullmatch(r"https://[A-Za-z0-9.-]{1,200}(:[0-9]{1,5})?", origin):
            raise ApiError("Railway only works when you open Cubby with https.")
        return {"ok": True, "url": await cubby.railway.start_login(origin)}

    @router.delete("/api/railway/login")
    async def cancel_login():
        await cubby.railway.cancel_login()
        return {"ok": True}

    @router.post("/api/mc/servers/{server_id}/railway")
    async def put_on_railway(server_id: str, request: Request):
        config = await connect_listener(cubby, server_id, request.headers["host"])
        return {"ok": True, "server": cubby.server_for_page(server_id, config)}

    return router


def make_public_router(cubby: Cubby) -> APIRouter:
    """What the listener asks, and the page where Railway sends you back."""
    router = APIRouter()
    renewed = set()  # one try for each server is enough, until Cubby starts again

    async def renew_listener(server_id: str, host: str) -> None:
        try:
            await connect_listener(cubby, server_id, host)
            print(f"[mc] {server_id}: Railway has the new listener", flush=True)
        except ApiError as problem:
            print(f"[mc] {server_id}: Railway keeps the old listener: {problem.message}", flush=True)

    @router.get("/api/railway/done")
    async def come_back(state: str = "", code: str = "", error: str = ""):
        """The page of Cubby in the other tab sees it, and goes on. Works without the login of Cubby: a phone with Cubby on
        its home screen opens Railway in another browser. `state` is the secret of this one login."""
        try:
            if error or not code:
                return _last_page("Not connected", await cubby.railway.refuse_login(state, error))
            await cubby.railway.finish_login(state, code)
        except ApiError as problem:
            return _last_page("Not connected", problem.message)
        return _last_page("Connected", "Go back to Cubby.", closes=True)

    @router.get("/api/gate/{code}")
    async def show(code: str, request: Request):
        server_id, config = await find_by_code(cubby, "gate_token", code)
        view = await what_listener_sees(cubby, server_id, config)
        # Only while the server is on: then nobody is waiting at the listener for a start.
        if view["status"] == "on" and config.get("gate_service") and server_id not in renewed:
            if is_listener_old(request.headers.get("user-agent", "")):
                renewed.add(server_id)
                cubby.in_background(renew_listener(server_id, request.headers["host"]))
        return {**view, "icon": await cubby.pictures.for_minecraft(server_id, config)}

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
