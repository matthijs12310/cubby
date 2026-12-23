"""Is there a newer Cubby, and installing it. It comes from GitHub, so that is where we look."""

import asyncio
import re
import time
import urllib.request

import modal
from fastapi import APIRouter

from ..cubby import Cubby
from ..errors import ApiError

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

    async def work_now() -> dict | None:
        """What servers/self_update.py is doing. It writes its own problems down, but Modal can also stop it."""
        now = await cubby.read("update")
        if not isinstance(now, dict) or now.get("step") != "busy":
            return now if isinstance(now, dict) and now.get("step") == "error" else None
        call = await cubby.read("update_call")
        try:
            await modal.FunctionCall.from_id(str(call)).get.aio(timeout=0)
        except TimeoutError:
            return now  # it still works
        except Exception as error:
            print(f"[update] {error!r}", flush=True)
        now = await cubby.read("update")
        if isinstance(now, dict) and now.get("step") == "busy":
            now = {"step": "error", "problem": "Modal stopped the update."}
            await cubby.state.put("update", now)
        return now if isinstance(now, dict) and now.get("step") == "error" else None

    @router.get("/api/update")
    async def newest():
        """`newest` is "" when GitHub does not answer. A page that is open since before the update sees it in `version`.
        `work`: the update that is going on, or that went wrong."""
        if not is_saved:
            await save_own()
        if time.monotonic() - last["at"] > LOOK_AGAIN_SECONDS:
            last["at"] = time.monotonic()
            try:
                last["newest"] = await asyncio.to_thread(read_newest)
            except Exception as error:
                print(f"[update] {error!r}", flush=True)
        return {"ok": True, "newest": last["newest"], "version": version, "work": await work_now()}

    @router.post("/api/update")
    async def start():
        async with cubby.lock:
            work = await work_now()
            if work and work["step"] == "busy":
                return {"ok": True, "work": work}
            work = {"step": "busy", "text": "Waiting for a machine", "part": 0.03, "started": time.time()}
            try:
                await cubby.state.put("update", work)
                call = await cubby.modal.update_cubby.spawn.aio()
                await cubby.state.put("update_call", call.object_id)
            except Exception as error:
                await cubby.state.pop("update")
                raise ApiError("Modal is not answering. Try again.", 502) from error
        return {"ok": True, "work": work}

    @router.delete("/api/update")
    async def forget_problem():
        work = await work_now()
        if work and work["step"] == "error":
            await cubby.state.pop("update")
        return {"ok": True}

    return router
