"""Players of a server: who is online, operators, whitelist and bans."""

import asyncio
import json
from urllib.parse import quote

from fastapi import APIRouter, Request

from servers import bedrock, pumpkin, software

from ..cubby import Cubby
from ..errors import ApiError
from ..server_settings import clean_config, kind_of
from .body import read_json


async def saved_names(cubby: Cubby, server_id: str, file: str) -> list[str]:
    """The player names in one of the server's own files, like whitelist.json."""
    try:
        folder = f"/servers/{server_id}"
        if kind_of(await cubby.server(server_id)) == "pumpkin":
            folder += f"/{pumpkin.LISTS}"
        entries = json.loads(await cubby.read_file(f"{folder}/{file}"))
        return [str(entry["name"]) for entry in entries if entry.get("name")]
    except Exception:
        return []


async def whitelist_of(cubby: Cubby, server_id: str) -> list[str]:
    """Also the names from the steps of "New server": the server puts them on its whitelist at its first start."""
    names = await saved_names(cubby, server_id, "whitelist.json")
    waiting = (await cubby.server(server_id)).get("allow") or []
    if not waiting:
        return names
    try:
        await cubby.read_file(f"/servers/{server_id}/.mcg_allowed")
        return names  # done. Someone who is not there now was removed
    except Exception:
        known = {name.lower() for name in names}
        return names + [name for name in waiting if name.lower() not in known]


async def bedrock_lists(cubby: Cubby, server_id: str) -> dict:
    async def content(file: str, empty):
        try:
            return json.loads(await cubby.read_file(f"/servers/{server_id}/{file}"))
        except Exception:
            return empty

    return bedrock.lists(*await asyncio.gather(
        content("allowlist.json", []), content("permissions.json", []), content(bedrock.PLAYERS, {})))


async def terraria_banned(cubby: Cubby, server_id: str) -> list[str]:
    """The lines "//name" in banlist.txt."""
    try:
        text = (await cubby.read_file(f"/servers/{server_id}/banlist.txt")).decode(errors="replace")
    except Exception:
        return []
    return list(dict.fromkeys(line[2:].strip() for line in text.splitlines() if line.startswith("//")))


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.get("/api/mc/servers/{server_id}/players")
    async def players(server_id: str, since: str = ""):
        """With `since` (the "v" of the last answer) it answers when something changed, or after 20 s."""
        config = await cubby.server(server_id)
        run = await cubby.runs.find(server_id)
        if run:
            try:
                answer = None
                if since:
                    answer = await cubby.runs.call(run, "GET", f"/api/players?since={quote(since)}", timeout=26)
                if answer is None or answer.status_code == 404:  # older supervisors don't know "since"
                    answer = await cubby.runs.call(run, "GET", "/api/players")
                live = answer.json() if answer.status_code != 404 else None
            except Exception:
                pass  # still booting: show the saved lists
            else:
                if live is None:
                    raise ApiError("Restart the server once to manage players here.", 409)
                return {**live, "live": True}
        if kind_of(config) in software.TERRARIA_KINDS:
            return {"ok": True, "live": False, "online": [], "ops": [], "whitelist": [], "whitelist_on": False,
                    "banned": await terraria_banned(cubby, server_id)}
        whitelist_on = bool((config.get("props") or {}).get("white-list"))
        if kind_of(config) == "bedrock":
            return {"ok": True, "live": False, "online": [], "whitelist_on": whitelist_on, **await bedrock_lists(cubby, server_id)}
        operators, whitelist, banned = await asyncio.gather(
            saved_names(cubby, server_id, "ops.json"),
            whitelist_of(cubby, server_id),
            saved_names(cubby, server_id, "banned-players.json"),
        )
        return {
            "ok": True, "live": False, "online": [], "ops": operators, "whitelist": whitelist, "banned": banned,
            "whitelist_on": whitelist_on,
        }

    @router.post("/api/mc/servers/{server_id}/players")
    async def player_action(server_id: str, request: Request):
        sent = await read_json(request)
        action = str(sent.get("action") or "")
        if action in ("whitelist-on", "whitelist-off"):
            # Also a setting, so it stays the same after a restart.
            async with cubby.change_server(server_id) as config:
                config.update(clean_config({"props": {"white-list": action == "whitelist-on"}}, config))
            if not await cubby.runs.find(server_id):
                return {"ok": True, "text": "Saved"}
        run = await cubby.runs.find(server_id)
        if not run:
            raise ApiError("Start the server first.", 409)
        return await cubby.runs.answer_of(run, "POST", "/api/players", {"action": action, "name": sent.get("name")}, timeout=12)

    return router
