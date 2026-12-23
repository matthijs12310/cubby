"""Asks Minekube if you can have a name, before the server starts.

There, a name belongs to the first one who uses it, with a key that nobody else knows. So asking is the same as what a
server does: connect with a name and a key. The answer is yes (then the name is ours from now on), or 401. The server must
use the same key later, so it is in its config, and servers/minekube_gate.py puts it where Minekube's programs look.
"""

import asyncio
import base64
import json
import secrets
import ssl

HOST = "watch-connect.minekube.net"
# Where a server that used Minekube before has its key. See servers/minekube_gate.py.
KEY_FILES = ("plugins/connect/token.json", ".gate/connect.json")

KEYS = "minekube_keys"  # in the Dict: {name: key}, also of names that no server uses now. Without its key a name is lost

YES, TAKEN, NOT_ALLOWED, NO_ANSWER = "yes", "taken", "not allowed", "no answer"


async def ask_for_name(name: str, key: str) -> str:
    """YES also keeps the name for this key."""
    try:
        return await asyncio.wait_for(_ask(name, key), 8)
    except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, ValueError, IndexError):
        return NO_ANSWER


async def _ask(name: str, key: str) -> str:
    reader, writer = await asyncio.open_connection(HOST, 443, ssl=ssl.create_default_context())
    try:
        headers = {
            "Host": HOST, "Upgrade": "websocket", "Connection": "Upgrade", "Sec-WebSocket-Version": "13",
            "Sec-WebSocket-Key": base64.b64encode(secrets.token_bytes(16)).decode(),
            "Authorization": f"Bearer {key}", "Connect-Endpoint": name,
        }
        writer.write(("GET / HTTP/1.1\r\n" + "".join(f"{key}: {value}\r\n" for key, value in headers.items()) + "\r\n").encode())
        await writer.drain()
        status = int((await reader.readline()).split()[1])
    finally:
        writer.close()
    return {101: YES, 401: TAKEN, 400: NOT_ALLOWED}.get(status, NO_ANSWER)


async def key_for(cubby, server_id: str, config: dict, name: str) -> str:
    """The key that has this name. Else the one of this server, or a new one."""
    return ((await cubby.read(KEYS, {}) or {}).get(name) or await _key_of_server(cubby, server_id, config)
            or f"T-{secrets.token_hex(10)}")  # like the ones that their programs make


async def remember(cubby, name: str, key: str) -> None:
    """So you can use the name again, for this server or another one."""
    async with cubby.lock:
        keys = await cubby.state.get(KEYS, {}) or {}
        if keys.get(name) != key:
            await cubby.state.put(KEYS, {**keys, name: key})


async def remember_key_of(cubby, server_id: str) -> None:
    """Call it before the files of a server are deleted."""
    config = (await cubby.servers()).get(server_id) or {}
    if name := config.get("minekube_name"):
        if key := await _key_of_server(cubby, server_id, config):
            await remember(cubby, name, key)
            if not config.get("minekube_key"):  # after a reset it still needs it
                async with cubby.change_server(server_id) as changed:
                    changed["minekube_key"] = key


async def _key_of_server(cubby, server_id: str, config: dict) -> str:
    """An older server has it only in its files."""
    if config.get("minekube_key"):
        return config["minekube_key"]
    for name in KEY_FILES:
        try:
            key = json.loads(await cubby.read_file(f"/servers/{server_id}/{name}"))["token"]
        except Exception:
            continue  # not used yet
        if isinstance(key, str) and key.isascii() and key.isprintable() and 0 < len(key) < 200:
            return key
    return ""
