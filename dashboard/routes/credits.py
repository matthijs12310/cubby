"""How much of Modal's monthly credit is left. Modal tells what you used, but not how much credit you get:
that is $30 with a credit card linked, and $1 without. So the page asks that, until the use shows it."""

import time

import modal
from fastapi import APIRouter, Request

from ..cubby import Cubby
from ..errors import ApiError
from .body import read_json

WITH_CARD = 30
WITHOUT_CARD = 1
SURELY_A_CARD = 1.5  # Modal stops everything a little after the credit is used, so above this there is a card
ASK_AGAIN_SECONDS = 300


async def used_this_month() -> float:
    """In dollars, after what is free for everyone (storage, network)."""
    month = await modal.Workspace.from_context().billing.summary.aio()
    free = sum(amount for name, amount in month.adjustments.items() if name != "Credits")
    return max(0.0, float(month.metered_cost + free))


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()
    last = {"at": float("-inf"), "used": 0.0}

    @router.get("/api/credits")
    async def show():
        if time.monotonic() - last["at"] > ASK_AGAIN_SECONDS:
            try:
                last.update(used=await used_this_month(), at=time.monotonic())
            except Exception as error:  # also when this version of Modal can't tell it
                raise ApiError("Modal does not tell the use", 502) from error
        has_card = bool(await cubby.read("has_card"))
        is_sure = has_card or last["used"] > SURELY_A_CARD
        if is_sure and not has_card:
            await cubby.state.put("has_card", True)  # next month starts at zero again
        credit = WITH_CARD if is_sure else WITHOUT_CARD
        return {"ok": True, "used": last["used"], "credit": credit, "left": max(0.0, credit - last["used"])}

    @router.post("/api/credits")
    async def change(request: Request):
        await cubby.state.put("has_card", bool((await read_json(request)).get("has_card")))
        return await show()

    return router
