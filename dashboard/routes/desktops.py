"""The desktops (Windows and Linux): make, start, stop, reset, delete, and the screen.
The session itself runs in servers/desktops.py."""

import asyncio
import re
import ssl
import time

import modal
from fastapi import APIRouter, Request, WebSocket
from fastapi.responses import Response

from servers import desktops as machines
from servers import devbox, linux
from servers.desktops import Saved

from ..cubby import Cubby
from ..desktop_settings import clean_settings
from ..errors import ApiError
from .body import read_json

ON = ("starting", "running", "saving")
PUBLIC_KEY = re.compile(r"(ssh-|ecdsa-|sk-)[a-z0-9@.-]+ [A-Za-z0-9+/=]{40,}( .*)?")
SSH_KEYS = "ssh_keys"  # your public keys, for all devboxes


async def current_state(cubby: Cubby, desktop_id: str, recent: bool = False) -> dict:
    read = cubby.read_recent if recent else cubby.read
    state_key = Saved.key(desktop_id, "state")
    state, disk = await asyncio.gather(read(state_key), read(Saved.key(desktop_id, "disk")))
    if not isinstance(state, dict):
        state = machines.default_state()
    if state.get("status") in ON and state.get("call_id") and not await _is_running(state["call_id"]):
        state = {**machines.default_state(), "error": state.get("error")}
        await cubby.state.put(state_key, state)
    state = {**state, "disk": None}
    if isinstance(disk, dict) and disk.get("image_id"):
        state["disk"] = {
            "saved_at": disk.get("saved_at"),
            "mem_size": disk.get("mem_size"),
            "mem_expires": disk.get("mem_expires") if disk.get("mem_id") else None,
        }
    return state


async def _is_running(call_id: str) -> bool:
    try:
        await modal.FunctionCall.from_id(call_id).get.aio(timeout=0)
    except TimeoutError:
        return True  # no result yet
    except Exception:
        pass
    return False


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()
    address = "/api/desktops/{desktop_id}"

    def systems() -> list[dict]:
        """What you can choose, with the prices."""
        return [
            {
                "id": system,
                "name": name,
                "sizes": [{"id": size_id, **size, "cost_hour": machines.size_cost(system, size_id, cubby.region)}
                          for size_id, size in machines.sizes_of(system).items()],
                "extras": [{"id": extra, "name": it["name"], "about": it.get("about", "")} for extra, it in devbox.EXTRAS.items()]
                if system == "devbox" else [],
                "looks": [] if system not in linux.DISTROS else [{"id": look, "name": it["name"]} for look, it in linux.looks_of(system).items()],
            }
            for system, name in machines.SYSTEMS.items()
        ]

    @router.get("/api/desktops")
    async def list_desktops():
        desktops = await cubby.desktops.all(recent=True)
        states = await asyncio.gather(*[current_state(cubby, desktop_id, recent=True) for desktop_id in desktops])
        items = [{"id": desktop_id, **settings, "state": state}
                 for (desktop_id, settings), state in zip(desktops.items(), states)]
        items.sort(key=lambda desktop: desktop.get("created_at") or 0)
        return {"ok": True, "desktops": items, "systems": systems(), "region": cubby.region}

    @router.post("/api/desktops")
    async def create(request: Request):
        return {"ok": True, "id": await cubby.desktops.add(await read_json(request))}

    @router.patch(address)
    async def change(desktop_id: str, request: Request):
        sent = await read_json(request)
        async with cubby.desktops.change() as desktops:
            if desktop_id not in desktops:
                raise ApiError("Desktop not found", 404)
            desktops[desktop_id] = clean_settings(sent, desktops[desktop_id])
        return {"ok": True, "desktop": {"id": desktop_id, **desktops[desktop_id]}}

    @router.post(address + "/start")
    async def start(desktop_id: str):
        settings = await cubby.desktops.one(desktop_id)
        state = await current_state(cubby, desktop_id)
        if state["status"] in ON:
            return {"ok": True, "state": state}
        if settings["system"] == "devbox":
            settings = {**settings, "ssh_keys": await cubby.read(SSH_KEYS) or ""}
        call = await cubby.modal.run_desktop.spawn.aio(desktop_id, settings)
        state = {**machines.default_state(), "status": "starting", "step": "Starting", "call_id": call.object_id,
                 "size": settings["size"], "started_at": time.time()}
        await cubby.state.put(Saved.key(desktop_id, "state"), state)
        return {"ok": True, "state": state}

    @router.post(address + "/stop")
    async def stop(desktop_id: str, request: Request):
        """Saves the disk and stops. {"force": true}: ends the machine at once."""
        sent = await read_json(request)
        await cubby.desktops.one(desktop_id)
        state = await current_state(cubby, desktop_id)
        if sent.get("force") and state.get("call_id"):
            await force_stop(desktop_id, state)
        else:
            await send_command(desktop_id, state, "stop")
        return {"ok": True}

    async def force_stop(desktop_id: str, state: dict) -> None:
        try:
            await modal.FunctionCall.from_id(state["call_id"]).cancel.aio(terminate_containers=True)
        except Exception:
            pass
        if state.get("sandbox_id"):
            try:
                sandbox = await modal.Sandbox.from_id.aio(state["sandbox_id"])
                await sandbox.terminate.aio()
            except Exception:
                pass
        await cubby.state.put(Saved.key(desktop_id, "state"), machines.default_state())

    async def send_command(desktop_id: str, state: dict, action: str) -> None:
        """The session reads this every few seconds."""
        command = {"action": action, "at": time.time(), "call_id": state.get("call_id")}
        await cubby.state.put(Saved.key(desktop_id, "cmd"), command)

    @router.post(address + "/anywhere")
    async def anywhere(desktop_id: str):
        """No free machine in the region: also look in the rest of the world."""
        state = await current_state(cubby, desktop_id)
        if state["status"] != "starting" or not state.get("ask"):
            raise ApiError("It is not waiting for a computer.", 409)
        await send_command(desktop_id, state, "anywhere")
        return {"ok": True}

    @router.post(address + "/reset")
    async def reset(desktop_id: str):
        """Deletes the saved disk: the next start is clean."""
        await cubby.desktops.one(desktop_id)
        await must_be_off(desktop_id)
        await delete_disk(desktop_id)
        return {"ok": True}

    @router.delete(address)
    async def delete(desktop_id: str):
        await cubby.desktops.one(desktop_id)
        await must_be_off(desktop_id)
        await delete_disk(desktop_id)
        async with cubby.desktops.change() as desktops:
            desktops.pop(desktop_id, None)
        await asyncio.gather(*[cubby.state.pop(Saved.key(desktop_id, name)) for name in Saved.NAMES], return_exceptions=True)
        return {"ok": True}

    async def must_be_off(desktop_id: str) -> None:
        if (await current_state(cubby, desktop_id))["status"] in ON:
            raise ApiError("Stop it first.", 409)

    async def delete_disk(desktop_id: str) -> None:
        disk = await cubby.read(Saved.key(desktop_id, "disk"))
        if isinstance(disk, dict):
            clean_windows = machines.clean_image(await cubby.read("win_base"))  # stays: every new Windows starts from it
            for image_id in {disk.get("image_id"), disk.get("mem_base")} - {None, "", clean_windows}:
                try:
                    await modal.Image.objects.delete.aio(image_id)
                except Exception:
                    pass
        await cubby.state.pop(Saved.key(desktop_id, "disk"))

    @router.get(address + "/creds")
    async def credentials(desktop_id: str):
        settings = await cubby.desktops.one(desktop_id)
        saved = await cubby.read(Saved.key(desktop_id, "creds")) or {}
        return {"ok": True, "user": user_of(settings), "password": saved.get("admin_pw"), "vnc_password": saved.get("vnc_pw")}

    @router.get("/api/ssh-keys")
    async def ssh_keys():
        return {"ok": True, "keys": await cubby.read(SSH_KEYS) or ""}

    @router.put("/api/ssh-keys")
    async def save_ssh_keys(request: Request):
        lines = [line.strip() for line in str((await read_json(request)).get("keys") or "").splitlines() if line.strip()]
        if len(lines) > 20 or any(len(line) > 2000 for line in lines):
            raise ApiError("That is too much")
        if any("PRIVATE KEY" in line for line in lines):
            raise ApiError("That is the private key. Paste the one from the .pub file")
        if not all(PUBLIC_KEY.fullmatch(line) for line in lines):
            raise ApiError("That is not a public key. It starts with ssh-ed25519 or ssh-rsa")
        keys = "\n".join(lines)
        await cubby.state.put(SSH_KEYS, keys)
        return {"ok": True, "keys": keys}

    @router.get(address + "/rdp-file")
    async def rdp_file(desktop_id: str):
        """Opens in the Remote Desktop app of Windows."""
        settings = await cubby.desktops.one(desktop_id)
        state = await current_state(cubby, desktop_id)
        if not state.get("rdp"):
            raise ApiError("It is not running", 409)
        host, port = state["rdp"]
        lines = [
            f"full address:s:{host}:{port}",
            f"username:s:{user_of(settings)}",
            "prompt for credentials:i:1",
            "screen mode id:i:2",
            "session bpp:i:32",
            "networkautodetect:i:1",
            "bandwidthautodetect:i:1",
        ]
        return Response("".join(f"{line}\r\n" for line in lines), headers={
            "Content-Type": "application/x-rdp",
            "Content-Disposition": f'attachment; filename="{desktop_id}.rdp"',
        })

    return router


def user_of(settings: dict) -> str:
    return "Administrator" if settings["system"] == "windows" else linux.USER


def make_screen_router(cubby: Cubby, is_logged_in) -> APIRouter:
    """The screen in the browser. A WebSocket can not show a normal error, so this checks the login itself."""
    router = APIRouter()

    @router.websocket("/api/desktops/{desktop_id}/screen")
    async def screen(browser: WebSocket, desktop_id: str):
        origin = browser.headers.get("origin", "")
        from_our_page = not origin or origin.split("://", 1)[-1] == browser.headers.get("host", "")
        if not is_logged_in(browser) or not from_our_page:
            return await browser.close(code=4401)
        state = await cubby.read(Saved.key(desktop_id, "state")) or {}
        if not state.get("vnc") or state.get("status") != "running":
            return await browser.close(code=4409)

        asked_protocol = browser.headers.get("sec-websocket-protocol", "")
        await browser.accept(subprotocol="binary" if "binary" in asked_protocol else None)
        host, port = state["vnc"]
        try:
            from_desktop, to_desktop = await asyncio.open_connection(
                host, port, ssl=ssl.create_default_context(), server_hostname=host)
        except Exception:
            return await browser.close(code=1011)

        async def tell_someone_watches():
            while True:
                await cubby.state.put(Saved.key(desktop_id, "viewer_at"), time.time())
                await asyncio.sleep(20)

        async def browser_to_desktop():
            while True:
                message = await browser.receive()
                if message.get("type") == "websocket.disconnect":
                    return
                to_desktop.write(message.get("bytes") or (message.get("text") or "").encode())
                await to_desktop.drain()

        async def desktop_to_browser():
            while data := await from_desktop.read(65536):
                await browser.send_bytes(data)

        tasks = [asyncio.create_task(work()) for work in (tell_someone_watches, browser_to_desktop, desktop_to_browser)]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            to_desktop.close()
            try:
                await browser.close()
            except Exception:
                pass

    return router
