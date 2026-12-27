"""The end of the longest run: a server with players starts again by itself, and the players wait for it.

  1. The old server says in the chat that it restarts. It asks may_restart() for that.
  2. A minute before the end it asks open_room(): a small machine where the players can wait (servers/waiting_room.py).
  3. At the end it asks restart(), sends its players to that room, saves and stops.
  4. The room asks look() every two seconds. When the old machine is gone, that starts the new one.
  5. When the new server is ready, look() gives its address, and the room sends the players there.

In the Dict: mc_room:<id> = {code, restarts, started}, and mc_room_at:<id> = {code, address}, written by the room.
"""

import asyncio
import secrets
import time

from .errors import ApiError, NoAnswer

ROOM_IS_READY_S = 40
SHOWS_RESTART_S = 90  # so the page never shows a server that is off in between


class EndOfRun:
    def __init__(self, cubby):
        self.cubby = cubby
        self._lock = asyncio.Lock()  # so two players in the room don't start it twice
        self._restarting: dict[str, float] = {}  # server id -> since when

    async def _room(self, server_id: str) -> dict | None:
        room = await self.cubby.read(f"mc_room:{server_id}")
        return room if isinstance(room, dict) else None

    # ---- what the old server asks

    async def must_be_the_server(self, server_id: str, token: str) -> None:
        run = await self.cubby.runs.find(server_id)
        if not run or not secrets.compare_digest(str(run["token"]).encode(), token.encode()):
            raise ApiError("not found", 404)

    async def may_restart(self, server_id: str) -> bool:
        return bool((await self.cubby.server(server_id)).get("restart_at_end"))

    async def open_room(self, server_id: str) -> str:
        """The address where the players can wait. "" when there is none in time: then they have to join again."""
        home = await self.home()
        if not home:
            return ""
        room = {"code": secrets.token_urlsafe(18), "restarts": False, "started": False}
        await self.cubby.state.put(f"mc_room:{server_id}", room)
        await self.cubby.modal.waiting_room.spawn.aio(server_id, room["code"], f"{home}/api/room/{server_id}/{room['code']}")
        end = time.time() + ROOM_IS_READY_S
        while time.time() < end:
            place = await self.cubby.read_or(f"mc_room_at:{server_id}", None)
            if isinstance(place, dict) and place.get("code") == room["code"]:
                return place["address"]
            await asyncio.sleep(1)
        return ""

    async def restart(self, server_id: str) -> bool:
        async with self._lock:
            room = await self._room(server_id)
            if not room or room["started"] or not await self.may_restart(server_id):
                return False
            await self.cubby.state.put(f"mc_room:{server_id}", {**room, "restarts": True})
            self._restarting[server_id] = time.time()
            return True

    async def home(self) -> str:
        """The address of this dashboard. "" when Modal does not tell it."""
        try:
            return (await self.cubby.modal.dashboard.get_web_url.aio() or "").rstrip("/")
        except Exception as error:
            print(f"[mc] no address of the dashboard: {error!r}", flush=True)
            return ""

    # ---- what the room asks

    async def look(self, server_id: str, code: str) -> dict:
        """What the players in the room wait for. Starts the new server as soon as the old one is gone."""
        async with self._lock:
            room = await self._room(server_id)
            if not room or not secrets.compare_digest(room["code"].encode(), code.encode()):
                raise ApiError("not found", 404)
            if room["restarts"] and not room["started"] and not await self.cubby.runs.find_working(server_id):
                await self.cubby.state.put(f"mc_room:{server_id}", {**room, "started": True})
                room["started"] = True
                try:
                    await self.cubby.power.start(server_id)
                    print(f"[mc] {server_id} started again after its longest run", flush=True)
                except NoAnswer:  # the room asks again
                    await self.cubby.state.put(f"mc_room:{server_id}", {**room, "started": False})
                    raise
                except ApiError as error:
                    print(f"[mc] {server_id} did not start again: {error.message}", flush=True)
                    await self.cancel(server_id)
                    raise ApiError("not found", 404) from error
                self._restarting.pop(server_id, None)
        return room

    # ---- for the rest of the dashboard

    def is_restarting(self, server_id: str) -> bool:
        """Between the old machine and the new one."""
        return time.time() - self._restarting.get(server_id, 0) < SHOWS_RESTART_S

    async def cancel(self, server_id: str) -> None:
        """You pressed Stop: then it does not come back."""
        self._restarting.pop(server_id, None)
        await self.cubby.state.pop(f"mc_room:{server_id}")
