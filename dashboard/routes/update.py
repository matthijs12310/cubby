"""Is there a newer Cubby? An update installs what is on GitHub, so that is where we look."""

import asyncio
import re
import time
import urllib.request

from fastapi import APIRouter

from ..cubby import Cubby

NEWEST = "https://raw.githubusercontent.com/matthijs12310/cubby/main/pyproject.toml"
LOOK_AGAIN_SECONDS = 3600


def read_newest() -> str:
    """Like "0.28.0"."""
    request = urllib.request.Request(NEWEST, headers={"User-Agent": "cubby"})
    with urllib.request.urlopen(request, timeout=10) as answer:
        return re.search(r'(?m)^version = "(\d+\.\d+\.\d+)"', answer.read(20_000).decode())[1]


def numbers(version: str) -> list[int]:
    return [int(number) for number in re.findall(r"\d+", version)]


def make_router(cubby: Cubby, version: str) -> APIRouter:
    router = APIRouter()
    last = {"at": float("-inf"), "newest": ""}
    is_saved = False

    async def save_own() -> None:
        """The setup page reads it, to see if there is something to update."""
        nonlocal is_saved
        saved = str(await cubby.read("version") or "")
        if numbers(version) > numbers(saved):
            await cubby.state.put("version", version)
        is_saved = True

    @router.get("/api/update")
    async def newest():
        """`newest` is "" when GitHub does not answer. A page that is open since before the update sees it in `version`."""
        if not is_saved:
            await save_own()
        if time.monotonic() - last["at"] > LOOK_AGAIN_SECONDS:
            last["at"] = time.monotonic()
            try:
                last["newest"] = await asyncio.to_thread(read_newest)
            except Exception as error:
                print(f"[update] {error!r}", flush=True)
        return {"ok": True, "newest": last["newest"], "version": version}

    return router
