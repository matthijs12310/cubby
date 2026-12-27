"""The friends link: a page with its own address, where friends can see and start one server, and nothing else."""

import re
import secrets
import time
import unicodedata

from fastapi import APIRouter, Request

from servers import software

from ..cubby import Cubby
from ..errors import ApiError
from ..server_settings import kind_of
from .body import read_json

# The games on Steam. Terraria can start with an address, and then joins by itself.
STEAM_APPS = {"terraria": 105600, "tshock": 105600, "tmodloader": 1281930}

LINK_CODE = re.compile(r"[A-Za-z0-9_-]{1,40}")
LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"  # without the ones that look alike


def _random(length: int) -> str:
    return "".join(secrets.choice(LETTERS) for _ in range(length))


def _new_code(name: str, old: str, taken: set[str]) -> str:
    """The name of the server, so friends can remember the link. Who guesses it can start this one server, and nothing else.
    When another server has that name, 3 letters come after it. "New link" adds 6, which nobody can guess."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    plain = re.sub(r"[^a-z0-9]+", "-", plain)[:30].strip("-") or "server"
    if old.startswith(plain):
        return f"{plain}-{_random(6)}"
    code = plain
    while code in taken:
        code = f"{plain}-{_random(3)}"
    return code


async def find_by_code(cubby: Cubby, name: str, code: str) -> tuple[str, dict]:
    """The server with this secret code. `name`: "wake_token" (friends link) or "gate_token" (join to start)."""
    if LINK_CODE.fullmatch(code):
        typed = {code, code.lower()} if name == "wake_token" else {code}
        for server_id, config in (await cubby.servers(recent=True)).items():
            if config.get(name) and any(secrets.compare_digest(config[name], one) for one in typed):
                return server_id, config
    raise ApiError("not found", 404)


def _seconds_until_off(status: dict, restarts: bool) -> int | None:
    """When the server stops by itself: nobody plays, or its longest run is over."""
    comes_back = restarts and status.get("players")
    ends = [status["deadline"]] if status.get("deadline") and not comes_back else []
    idle_seconds = float(status.get("idle_min") or 0) * 60
    if idle_seconds and not status.get("players") and status.get("last_player_at"):
        ends.append(status["last_player_at"] + idle_seconds)
    now = status.get("now") or time.time()
    return max(0, round(min(ends) - now)) if ends else None


async def what_friends_see(cubby: Cubby, server_id: str, config: dict) -> dict:
    status = await cubby.status.of(server_id, config)
    join = status.get("join") or {}
    simple_status = {"stopped": "off", "running": "on", "error": "bad"}.get(status["status"], "wait")
    is_on = simple_status == "on"
    own_address = join.get(config["address"])
    address = (own_address or join.get("modal")) if is_on else None
    steam_app = STEAM_APPS.get(kind_of(config))
    return {
        "ok": True,
        "name": config["name"],
        "icon": config.get("icon") or "",
        "text": (config.get("look") or {}).get("text") or "",
        "version": await cubby.versions.to_show(status, config),
        "status": simple_status,
        "step": status.get("step") or "",
        "stopping": status["status"] == "stopping",
        "progress": status.get("progress"),
        "idle_min": config["idle_min"],
        "off_in": _seconds_until_off(status, config["restart_at_end"]) if is_on else None,
        "address": address,
        "instead": bool(address and not own_address),  # the address of Modal, because the picked one does not work
        "steam": steam_app,
        "second": join.get("modal") if steam_app and is_on and join.get("modal") != address else None,  # if playit fails
        "bedrock": join.get("bedrock") if is_on else None,  # the address for Bedrock players
        "players": status.get("players") or [],
        "max_players": status.get("max_players"),
        "mods": await _mods(cubby, server_id, kind_of(config)),
        "v": status.get("mark") if is_on else None,
    }


async def _mods(cubby: Cubby, server_id: str, kind: str) -> list[dict]:
    """The mods that friends may need too, with a link."""
    if software.KINDS[kind]["folder"] != "mods":
        return []
    site = "https://steamcommunity.com/sharedfiles/filedetails/?id=" if kind == "tmodloader" else "https://modrinth.com/project/"
    mods = (await cubby.read_recent(f"mc_plugins:{server_id}", {}) or {}).values()
    return sorted(({"title": mod["title"], "url": site + mod["slug"]} for mod in mods), key=lambda mod: mod["title"].lower())


async def start_for_friend(cubby: Cubby, server_id: str) -> None:
    try:
        await cubby.power.start(server_id)
    except ApiError as error:
        raise ApiError("could not start", 502) from error  # the details are for the owner only


def make_router(cubby: Cubby) -> APIRouter:
    """The switch in the settings."""
    router = APIRouter()

    @router.post("/api/mc/servers/{server_id}/wake")
    async def switch(server_id: str, request: Request):
        """{"action": "on"}, "new" (another link, the old one stops working) or "off"."""
        action = (await read_json(request)).get("action")
        if action not in ("on", "new", "off"):
            raise ApiError("Bad action")
        links = {one: config.get("wake_token") for one, config in (await cubby.servers()).items()}
        async with cubby.change_server(server_id) as config:
            if action == "off":
                config.pop("wake_token", None)
            elif action == "new" or not config.get("wake_token"):
                others = {link for one, link in links.items() if link and one != server_id}
                config["wake_token"] = _new_code(config["name"], config.get("wake_token") or "", others)
        return {"ok": True, "wake_token": config.get("wake_token")}

    return router


def make_public_router(cubby: Cubby) -> APIRouter:
    """What the friends page asks."""
    router = APIRouter()

    @router.get("/api/join/{code}")
    async def show(code: str, since: str = ""):
        """With `since` (the "v" of the last answer) it answers when someone joins or leaves, or after 20 s."""
        server_id, config = await find_by_code(cubby, "wake_token", code)
        if re.fullmatch(r"[0-9a-f]{16}", since) and (run := await cubby.runs.find(server_id)):
            try:
                await cubby.runs.call(run, "GET", f"/api/players?since={since}", timeout=26)
            except Exception:
                pass  # it is stopping: the answer below tells it
        return await what_friends_see(cubby, server_id, config)

    @router.get("/api/join/{code}/pic/{what}")
    async def picture(code: str, what: str):
        server_id, config = await find_by_code(cubby, "wake_token", code)
        return await cubby.pictures.answer(server_id, config, what)

    @router.post("/api/join/{code}")
    async def start(code: str):
        server_id, config = await find_by_code(cubby, "wake_token", code)
        await start_for_friend(cubby, server_id)
        return await what_friends_see(cubby, server_id, config)

    return router
