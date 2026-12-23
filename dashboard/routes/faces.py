"""The skins of Minecraft players, for their faces on the page. They come from Mojang, and those of Bedrock players from
Geyser, which made them. Only those two get the name. The page cuts the face out (frontend/src/lib/faces.js)."""

import asyncio
import base64
import json
import re
import time
from urllib.parse import quote

import httpx
from fastapi import APIRouter
from fastapi.responses import Response

from ..cubby import Cubby
from ..errors import ApiError

PROFILE = "https://api.mojang.com/users/profiles/minecraft/"
SKIN = "https://sessionserver.mojang.com/session/minecraft/profile/"
GEYSER = "https://api.geysermc.org/v2/"
TEXTURE = "https://textures.minecraft.net/texture/"
NAME = re.compile(r"\.?[A-Za-z0-9_]{1,16}")  # a dot in front: a Bedrock player on a Java server
TEXTURE_ID = re.compile(r"[0-9a-f]{30,64}")
MAX_BYTES = 100_000
MOST = 500
DAY, HOUR = 86400, 3600


async def _ask(http: httpx.AsyncClient, url: str):
    """The answer, or None when there is no such player."""
    answer = await http.get(url)
    if answer.status_code in (204, 404):
        return None
    answer.raise_for_status()
    return answer


async def _texture_of(http: httpx.AsyncClient, name: str) -> str:
    if name.startswith("."):
        player = await _ask(http, f"{GEYSER}xbox/xuid/{quote(name[1:].replace('_', ' '))}")
        skin = player and await _ask(http, f"{GEYSER}skin/{int(player.json()['xuid'])}")
        return str((skin.json() if skin else {}).get("texture_id") or "")
    player = await _ask(http, PROFILE + name)
    profile = player and await _ask(http, SKIN + quote(player.json()["id"]))
    if not profile:
        return ""
    textures = next(entry["value"] for entry in profile.json()["properties"] if entry["name"] == "textures")
    skin = json.loads(base64.b64decode(textures))["textures"].get("SKIN") or {}
    return str(skin.get("url") or "").rpartition("/")[2]


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()
    known: dict[str, tuple[float, bytes]] = {}  # name -> (good until, the skin or b"")
    few_at_once = asyncio.Semaphore(4)

    async def skin_of(name: str) -> bytes:
        async with few_at_once, httpx.AsyncClient(timeout=8) as http:
            texture = await _texture_of(http, name)
            if not TEXTURE_ID.fullmatch(texture):
                return b""
            picture = await _ask(http, TEXTURE + texture)
            is_right = picture and len(picture.content) <= MAX_BYTES and picture.content.startswith(b"\x89PNG")
            return picture.content if is_right else b""

    @router.get("/api/mc/account/{name}")
    async def account(name: str):
        """Is there a Minecraft account with this name? With its capital letters. `exists` is null when Mojang is busy."""
        if not re.fullmatch(r"\w{1,16}", name, re.ASCII):
            raise ApiError("Bad name")
        try:
            async with httpx.AsyncClient(timeout=6) as http:
                player = await _ask(http, PROFILE + name)
        except httpx.HTTPError:
            return {"ok": True, "exists": None, "name": name}
        return {"ok": True, "exists": bool(player), "name": player.json()["name"] if player else name}

    @router.get("/api/mc/pic/skin/{name}")
    async def skin(name: str):
        if not NAME.fullmatch(name):
            raise ApiError("Bad name")
        key = name.lower()
        until, picture = known.get(key, (0, b""))
        if until < time.time():
            try:
                picture = await skin_of(name)
            except Exception as error:  # busy, or it does not answer: the page shows the first letter
                print(f"[mc] no skin: {error!r}"[:200], flush=True)
                return Response(status_code=204, headers={"Cache-Control": "no-store"})
            if len(known) >= MOST:
                known.pop(next(iter(known)))
            known[key] = (time.time() + (DAY if picture else HOUR), picture)
        if not picture:
            return Response(status_code=204, headers={"Cache-Control": f"private, max-age={HOUR}"})
        return Response(picture, media_type="image/png", headers={"Cache-Control": f"private, max-age={DAY}"})

    return router
