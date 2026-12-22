"""The settings of the desktops, saved in the Dict as "desktops": {desktop id: settings}."""

import re
import secrets
import time
from contextlib import asynccontextmanager

from servers import devbox, linux
from servers.desktops import SIZES, SYSTEMS, Saved, sizes_of

from .errors import ApiError

MAX_DESKTOPS = 100
IDS = re.compile(r"[a-z0-9][a-z0-9-]{0,30}")
FIRST_WINDOWS = "windows"  # from before there could be more than one. Its things have other names in the Dict


def _number(value, lowest: int, highest: int) -> int:
    try:
        return max(lowest, min(highest, int(value)))
    except (TypeError, ValueError):
        raise ApiError("That is not a number") from None


def clean_settings(sent: dict, old: dict | None = None) -> dict:
    """What is saved, from what the page sent. The system and its look can't change later: they are on the disk."""
    if old is None:
        system = sent.get("system") if sent.get("system") in SYSTEMS else "windows"
        look = ""
        if system in linux.DISTROS:
            look = sent.get("look") if sent.get("look") in linux.looks_of(system) else "xfce"
        old = {"name": SYSTEMS[system], "system": system, "look": look,
               "size": "s", "idle_min": 15, "max_hours": 8, "keep_files": True, "keep_apps": False}
        if system == "devbox":
            old["extras"] = []
    new = dict(old)
    if name := str(sent.get("name") or "").strip()[:40]:
        new["name"] = name
    if sent.get("size") in sizes_of(new["system"]):
        new["size"] = sent["size"]
    if sent.get("idle_min") is not None:
        new["idle_min"] = _number(sent["idle_min"], 0, 240)
    if sent.get("max_hours") is not None:
        new["max_hours"] = _number(sent["max_hours"], 1, 23)
    for switch in ("keep_files", "keep_apps"):
        if switch in sent:
            new[switch] = sent[switch] is True
    if new["system"] == "devbox" and isinstance(sent.get("extras"), list):
        new["extras"] = [name for name in devbox.EXTRAS if name in sent["extras"]]
    if new["system"] != "windows" or not new["keep_files"]:
        new["keep_apps"] = False  # open apps need their files
    assert new["size"] in SIZES
    return new


class DesktopSettings:
    def __init__(self, cubby):
        self.cubby = cubby

    async def all(self, recent: bool = False) -> dict[str, dict]:
        read = self.cubby.read_recent if recent else self.cubby.read
        found = await read("desktops")
        if isinstance(found, dict):
            return found
        return await self._from_before(read)

    async def _from_before(self, read) -> dict[str, dict]:
        """There was one Windows without settings here. It only shows when it was used."""
        if await read(Saved.key(FIRST_WINDOWS, "creds")):
            return {FIRST_WINDOWS: clean_settings({"system": "windows"})}
        return {}

    async def one(self, desktop_id: str) -> dict:
        settings = (await self.all()).get(desktop_id)
        if not settings:
            raise ApiError("Desktop not found", 404)
        return settings

    @asynccontextmanager
    async def change(self):
        """Change the list inside `async with`, and it is saved after it. An error inside saves nothing."""
        async with self.cubby.lock:
            try:
                found = await self.cubby.state.get("desktops", None)
                desktops = found if isinstance(found, dict) else await self._from_before(self.cubby.state.get)
            except ApiError:
                raise
            except Exception as error:  # saving an empty list would lose all desktops
                raise ApiError("Modal is not answering. Try again.", 502) from error
            yield desktops
            await self.cubby.state.put("desktops", desktops)

    async def add(self, sent: dict) -> str:
        async with self.change() as desktops:
            if len(desktops) >= MAX_DESKTOPS:
                raise ApiError(f"You can have up to {MAX_DESKTOPS} desktops and devboxes.")
            settings = clean_settings(sent)
            name = re.sub(r"[^a-z0-9]+", "-", settings["name"].lower()).strip("-")[:20] or "desktop"
            desktop_id = name
            while desktop_id in desktops or desktop_id == FIRST_WINDOWS:
                desktop_id = f"{name}-{secrets.token_hex(2)}"
            desktops[desktop_id] = {**settings, "created_at": time.time()}
        return desktop_id
