"""The restart at the end of the longest run, see dashboard/end_of_run.py. Only the servers and their waiting room ask this."""

from fastapi import APIRouter, Request

from ..cubby import Cubby
from .join_to_start import what_listener_sees


def make_public_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()
    end = cubby.end_of_run

    @router.post("/api/end-of-run/{server_id}/{step}")
    async def ask(server_id: str, step: str, request: Request):
        """What a running server asks, with its own key."""
        await end.must_be_the_server(server_id, request.headers.get("authorization", "").removeprefix("Bearer "))
        if step == "room" and await end.may_restart(server_id):
            return {"ok": True, "address": await end.open_room(server_id)}
        if step == "restart":
            return {"ok": await end.restart(server_id)}
        return {"ok": step == "may-restart" and await end.may_restart(server_id)}

    @router.api_route("/api/room/{server_id}/{code}", methods=["GET", "POST"])
    async def look(server_id: str, code: str):
        """What the waiting room asks. The same answer as for the listener of join to start."""
        room = await end.look(server_id, code)
        view = await what_listener_sees(cubby, server_id, await cubby.server(server_id))
        if not room["started"]:  # the old server can still be on, and nobody may go back to it
            view.update(status="wait", stopping=False, address=None)
        elif view["status"] == "off":  # you stopped it again
            view["code"] = 404
        return {**view, "restarts": room["restarts"]}

    return router
