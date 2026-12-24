"""Where players wait while their server restarts at the end of its longest run.

A server gets a new machine then, because Modal stops every machine after 24 hours. So a minute before the end Cubby starts
this small machine. The old server sends its players here with Minecraft's own command /transfer. They see "Logging in..."
until the new server is ready, and then they go there by themselves. That is the same thing that the listener of join to start
does on Railway, so this runs that program (railway/main.py).

Its questions to the dashboard also start the new server, see dashboard/end_of_run.py.
"""

import asyncio
import time

PORT = 25565
WAITS_S = 600  # how long a player waits
OPEN_S = 840
FOR_NOTHING_S = 240  # closes when there is no restart after all, for example because you gave it more time
AFTER_READY_S = 40  # enough for everybody to leave


def run(state_dict, server_id: str, code: str, url: str) -> None:
    import modal

    from railway import main as listener

    listener.GATE_URL, listener.HOLD_S = url, WAITS_S

    async def main() -> None:
        door = await asyncio.start_server(listener.serve, "", PORT)
        async with door:
            await wait_until_done(listener)

    with modal.forward(PORT, unencrypted=True) as tunnel:
        host, port = tunnel.tcp_socket
        state_dict.put(f"mc_room_at:{server_id}", {"code": code, "address": f"{host}:{port}"})
        asyncio.run(main())


async def wait_until_done(listener) -> None:
    opened, ready_at = time.time(), None
    while time.time() - opened < OPEN_S:
        seen = await listener.dashboard()
        if seen.get("code") == 404:  # you pressed Stop, or it could not start
            await asyncio.sleep(8)  # the players that wait here hear it first
            return
        if seen.get("status") == "on":
            ready_at = ready_at or time.time()
            if time.time() - ready_at > AFTER_READY_S:
                return
        elif seen.get("ok") and not seen.get("restarts") and time.time() - opened > FOR_NOTHING_S:
            return
        await asyncio.sleep(2)
