"""Join to start: a tiny always-reachable door for one Minecraft server.

It sleeps on Railway for free. When a player joins, it asks the dashboard to start the server, keeps the
player on "Logging in..." until the server is ready, and then sends the game on to the real address. Nothing
of the game itself goes through here.

Sending on exists since Minecraft 1.20.5, and new versions can change it (see SEND_ON). Players with a version
that is not in that list get a message with the address to join.

Setting: GATE_URL, the secret address from the dashboard (server settings, "Join to start").
"""

import asyncio
import json
import os
import time
import urllib.error
import urllib.request
import uuid

VERSION = 3  # one more when this file changes: Cubby then puts the new one on Railway by itself
GATE_URL = os.environ.get("GATE_URL", "").strip()
PORT = int(os.environ.get("MC_PORT", 25565))
HOLD_S = 150  # how long a player waits on "Logging in..."
QUERY_SINCE = 393  # Minecraft 1.13: older games can't be kept waiting
MAX_CONNECTIONS = 200

# How to send a player on, per protocol version (first, last): number of the transfer message, what follows the
# profile in "login finished", and what follows the address. Checked in Mojang's own server files.
SEND_ON = {
    (766, 767): (0x0B, b"\1", b""),  # 1.20.5 - 1.21.1: strict error handling
    (768, 775): (0x0B, b"", b""),  # 1.21.2 - 26.1.2
    (776, 776): (0x0B, bytes(16), b""),  # 26.2: session id
    (777, 777): (0x0C, bytes(16), b""),  # 26.3
    (778, 779): (0x0C, bytes(17), b"\0"),  # 26.4 - 26.4.1: session id, no options; no properties
}

state = {"at": 0.0, "data": None}
real = {"at": 0.0, "for": None, "list": None}  # what the real server said for the server list
open_connections = 0


# ---- Minecraft packets
def varint(n: int) -> bytes:
    out = bytearray()
    while True:
        b, n = n & 127, n >> 7
        out.append(b | (128 if n else 0))
        if not n:
            return bytes(out)


def take(buf: bytes) -> tuple[int, bytes]:
    n = 0
    for i in range(5):
        n |= (buf[i] & 127) << (7 * i)
        if not buf[i] & 128:
            return n, buf[i + 1:]
    raise ValueError("bad number")


def packet(pid: int, data: bytes) -> bytes:
    body = varint(pid) + data
    return varint(len(body)) + body


def string(s: str) -> bytes:
    b = s.encode()
    return varint(len(b)) + b


async def read_packet(r: asyncio.StreamReader, limit: int = 4096) -> bytes:
    n = 0
    for i in range(3):
        b = (await r.readexactly(1))[0]
        n |= (b & 127) << (7 * i)
        if not b & 128:
            break
    if not 0 < n <= limit:
        raise ValueError("not a Minecraft packet")
    return await r.readexactly(n)


# ---- dashboard
def _call(player: str | None) -> dict:
    req = urllib.request.Request(GATE_URL, headers={"Content-Type": "application/json", "User-Agent": f"cubby-gate/{VERSION}"},
                                 data=json.dumps({"player": player}).encode() if player else None)
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {"ok": False, "code": e.code}
    except Exception as e:
        print("dashboard:", type(e).__name__, flush=True)
        return {"ok": False, "code": 0}


async def dashboard(player: str | None = None, max_age: float = 0) -> dict:
    """State of the server; with a player name it is also started."""
    if not player and state["data"] and time.time() - state["at"] < max_age:
        return state["data"]
    d = await asyncio.to_thread(_call, player)
    if d.get("ok"):
        state.update(at=time.time(), data=d)
    return d


# ---- connections
async def send_on(proto: int, name: str, address: str, r, w) -> bool:
    """Tells the game to go to the real server. False: this version can't do that."""
    how = next((v for (a, b), v in SEND_ON.items() if a <= proto <= b), None)
    if not how:
        return False
    number, after_profile, after_address = how
    host, _, port = address.partition(":")
    profile = uuid.uuid3(uuid.NAMESPACE_DNS, name).bytes + string(name) + varint(0)
    w.write(packet(2, profile + after_profile))
    await w.drain()
    await asyncio.wait_for(read_packet(r), 20)  # "login acknowledged"
    w.write(packet(number, string(host) + varint(int(port or 25565)) + after_address))
    await w.drain()
    try:
        await asyncio.wait_for(r.read(), 10)  # the game closes the connection itself
    except TimeoutError:
        pass
    return True


async def ask_server(proto: int, address: str) -> dict | None:
    """What the real server shows in the server list: its text, players and version. None when it does not answer."""
    if real["for"] == (proto, address) and time.time() - real["at"] < 10:
        return real["list"]
    host, _, port = address.partition(":")
    found, w = None, None
    try:
        async with asyncio.timeout(3):
            r, w = await asyncio.open_connection(host, int(port or 25565))
            hello = varint(proto) + string(host) + int(port or 25565).to_bytes(2, "big") + b"\1"
            w.write(packet(0, hello) + packet(0, b""))
            size, text = take(take(await read_packet(r, 200_000))[1])
            answer = json.loads(text[:size])
            found = answer if isinstance(answer, dict) and "description" in answer else None
    except (OSError, ValueError, IndexError, TimeoutError, asyncio.IncompleteReadError):
        pass
    finally:
        if w:
            w.close()
    real.update({"at": time.time(), "for": (proto, address), "list": found})
    return found


async def server_list(proto: int, r, w) -> None:
    try:
        d = await asyncio.wait_for(dashboard(max_age=10), 4)
    except TimeoutError:
        d = {}
    # Minecraft refuses a longer answer.
    icon = {"favicon": f"data:image/png;base64,{d['icon']}"} if 0 < len(d.get("icon") or "") < 30_000 else {}
    is_on = d.get("status") == "on"
    # The server itself is on: show what it says, as if it was at this address.
    answer = await ask_server(proto, d["address"]) if is_on and d.get("address") else None
    if not answer:
        name = d.get("name") or "Minecraft server"
        text = "Stopping..." if d.get("stopping") else "Starting..." if d.get("status") == "wait" else "Asleep - join to start"
        answer = {
            **icon,
            "version": {"name": "Cubby", "protocol": proto},
            "players": {"max": d.get("max_players") or 0, "online": d.get("online") or 0},
            "description": {"text": (d.get("motd") or name) if is_on else f"{name}\n{text}"},
        }
    await read_packet(r)
    w.write(packet(0, string(json.dumps(answer))))
    await w.drain()
    ping = await read_packet(r)
    w.write(packet(1, ping[1:]))
    await w.drain()


async def join(proto: int, name: str, r, w) -> None:
    async def kick(text: str) -> None:
        w.write(packet(0, string(json.dumps({"text": text}))))
        await w.drain()

    d = await dashboard()
    end, query, is_asked = time.time() + HOLD_S, 0, False
    while True:
        if d.get("status") == "off" and not is_asked:  # also when it was still stopping when they came
            is_asked = True
            print("server is off, asked to start by", name, flush=True)
            d = await dashboard(player=name)
            if d.get("code") == 403:
                return await kick("The server is off, and you are not on the list of players who can start it.")
        if d.get("status") == "on" and d.get("address"):
            if d.get("transfer") and await send_on(proto, name, d["address"], r, w):
                return
            return await kick(f"The server is on. Join with this address: {d['address']}")
        elif d.get("code") == 404:
            return await kick("This address is not connected to a server any more.")
        elif d.get("status") == "bad":
            return await kick("The server has a problem. Ask the owner to look at it.")
        if proto < QUERY_SINCE:
            return await kick("The server is starting. Join again in a minute.")
        if time.time() > end:
            return await kick("The server is still starting. Join again in a minute.")
        # A question that every game answers with "I don't know": keeps the connection alive.
        query += 1
        w.write(packet(4, varint(query) + string("cubby:wait")))
        await w.drain()
        await asyncio.wait_for(read_packet(r), 20)
        await asyncio.sleep(3)
        d = await dashboard()


async def serve(r, w) -> None:
    global open_connections
    if open_connections >= MAX_CONNECTIONS:
        return w.close()
    open_connections += 1
    try:
        hello = await asyncio.wait_for(read_packet(r), 10)
        pid, p = take(hello)
        proto, p = take(p)
        if pid != 0:
            return
        if p[-1] == 1:
            await asyncio.wait_for(server_list(proto, r, w), 60)
        elif p[-1] in (2, 3):
            login = await asyncio.wait_for(read_packet(r), 10)
            n, q = take(take(login)[1])
            name = q[:n].decode("ascii")
            await join(proto, name, r, w)
    except (OSError, ValueError, IndexError, TimeoutError, asyncio.IncompleteReadError):
        pass  # a scanner, or the player left
    finally:
        open_connections -= 1
        w.close()


async def main() -> None:
    if not GATE_URL.startswith("https://"):
        raise SystemExit("GATE_URL is missing. Copy it from the dashboard: server settings, Join to start.")
    server = await asyncio.start_server(serve, "", PORT)
    print("ready", flush=True)
    await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
