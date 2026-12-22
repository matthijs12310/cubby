"""The Windows VPS: start, stop, reset, and the screen. The session itself runs in servers/windows.py."""

import asyncio
import ssl
import time

import modal
from fastapi import APIRouter, Request, WebSocket
from fastapi.responses import Response

from servers import windows

from ..cubby import Cubby
from ..errors import ApiError
from .body import read_json

ON = ("starting", "running", "saving")


async def current_state(cubby: Cubby, recent: bool = False) -> dict:
    read = cubby.read_recent if recent else cubby.read
    state, disk = await asyncio.gather(read("win"), read("win_disk"))
    if not isinstance(state, dict):
        state = windows.default_state()
    if state.get("status") in ON and state.get("call_id") and not await _is_running(state["call_id"]):
        state = {**windows.default_state(), "error": state.get("error")}
        await cubby.state.put("win", state)
    state["disk"] = None
    if isinstance(disk, dict) and disk.get("image_id"):
        state["disk"] = {
            "saved_at": disk.get("saved_at"),
            "mem_size": disk.get("mem_size"),
            "mem_expires": disk.get("mem_expires") if disk.get("mem_id") else None,
        }
    state["region"] = cubby.region
    state["sizes"] = {name: {**size, "cost_hour": windows.size_cost(name, cubby.region)}
                      for name, size in windows.SIZES.items()}
    return state


async def _is_running(call_id: str) -> bool:
    try:
        await modal.FunctionCall.from_id(call_id).get.aio(timeout=0)
    except TimeoutError:
        return True  # no result yet
    except Exception:
        pass
    return False


def _number(value, default: int, lowest: int, highest: int) -> int:
    return max(lowest, min(highest, int(default if value is None else value)))


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.get("/api/win/status")
    async def status():
        return {"ok": True, "state": await current_state(cubby, recent=True)}

    @router.post("/api/win/start")
    async def start(request: Request):
        sent = await read_json(request)
        state = await current_state(cubby)
        if state["status"] in ON:
            return {"ok": True, "state": state}
        size = sent.get("size") if sent.get("size") in windows.SIZES else "s"
        call = await cubby.modal.run_windows.spawn.aio(
            size,
            _number(sent.get("idle_min"), 15, 0, 240),
            _number(sent.get("max_hours") or None, 8, 1, 23),
            sent.get("keep_disk", True) is not False,
            sent.get("fast_resume") is True,
        )
        state = {**windows.default_state(), "status": "starting", "step": "Starting", "call_id": call.object_id,
                 "size": size, "started_at": time.time()}
        await cubby.state.put("win", state)
        return {"ok": True, "state": state}

    @router.post("/api/win/stop")
    async def stop(request: Request):
        """Saves the disk and stops. {"discard": true}: without saving. {"force": true}: ends the machine at once."""
        sent = await read_json(request)
        state = await current_state(cubby)
        if sent.get("force") and state.get("call_id"):
            await force_stop(state)
            return {"ok": True}
        await send_command(state, "stop", discard=bool(sent.get("discard")))
        return {"ok": True}

    async def force_stop(state: dict) -> None:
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
        await cubby.state.put("win", windows.default_state())

    async def send_command(state: dict, action: str, **more) -> None:
        """The session reads this every few seconds."""
        await cubby.state.put("win_cmd", {"action": action, **more, "at": time.time(), "call_id": state.get("call_id")})

    @router.post("/api/win/anywhere")
    async def anywhere():
        """No free machine in the region: also look in the rest of the world."""
        state = await current_state(cubby)
        if state["status"] != "starting" or not state.get("ask"):
            raise ApiError("Windows is not waiting for a computer.", 409)
        await send_command(state, "anywhere")
        return {"ok": True}

    @router.post("/api/win/reset")
    async def reset():
        """Deletes the saved disk: the next start is a clean Windows."""
        if (await current_state(cubby))["status"] != "stopped":
            raise ApiError("Stop Windows first.", 409)
        disk = await cubby.read("win_disk")
        if isinstance(disk, dict):
            clean_windows = windows.clean_image(await cubby.read("win_base"))  # stays: every new disk starts from it
            for image_id in {disk.get("image_id"), disk.get("mem_base")} - {None, "", clean_windows}:
                try:
                    await modal.Image.objects.delete.aio(image_id)
                except Exception:
                    pass
        await cubby.state.pop("win_disk")
        return {"ok": True}

    @router.get("/api/win/creds")
    async def credentials():
        state = await current_state(cubby)
        saved = await cubby.read("win_creds") or {}
        rdp = state.get("rdp")
        return {"ok": True, "user": "Administrator", "password": saved.get("admin_pw"),
                "vnc_password": saved.get("vnc_pw"), "rdp": f"{rdp[0]}:{rdp[1]}" if rdp else None}

    @router.get("/api/win/rdp-file")
    async def rdp_file():
        """Opens in the Remote Desktop app of Windows."""
        state = await current_state(cubby)
        if not state.get("rdp"):
            raise ApiError("Windows is not running", 409)
        host, port = state["rdp"]
        lines = [
            f"full address:s:{host}:{port}",
            "username:s:Administrator",
            "prompt for credentials:i:1",
            "screen mode id:i:2",
            "session bpp:i:32",
            "networkautodetect:i:1",
            "bandwidthautodetect:i:1",
        ]
        return Response("".join(f"{line}\r\n" for line in lines), headers={
            "Content-Type": "application/x-rdp",
            "Content-Disposition": 'attachment; filename="modal-windows.rdp"',
        })

    return router


def make_screen_router(cubby: Cubby, is_logged_in) -> APIRouter:
    """The screen in the browser. A WebSocket can not show a normal error, so this checks the login itself."""
    router = APIRouter()

    @router.websocket("/api/win/vnc")
    async def screen(browser: WebSocket):
        origin = browser.headers.get("origin", "")
        from_our_page = not origin or origin.split("://", 1)[-1] == browser.headers.get("host", "")
        if not is_logged_in(browser) or not from_our_page:
            return await browser.close(code=4401)
        state = await cubby.read("win") or {}
        if not state.get("vnc") or state.get("status") != "running":
            return await browser.close(code=4409)

        asked_protocol = browser.headers.get("sec-websocket-protocol", "")
        await browser.accept(subprotocol="binary" if "binary" in asked_protocol else None)
        host, port = state["vnc"]
        try:
            from_windows, to_windows = await asyncio.open_connection(
                host, port, ssl=ssl.create_default_context(), server_hostname=host)
        except Exception:
            return await browser.close(code=1011)

        async def tell_someone_watches():
            while True:
                await cubby.state.put("win_viewer_at", time.time())
                await asyncio.sleep(20)

        async def browser_to_windows():
            while True:
                message = await browser.receive()
                if message.get("type") == "websocket.disconnect":
                    return
                to_windows.write(message.get("bytes") or (message.get("text") or "").encode())
                await to_windows.drain()

        async def windows_to_browser():
            while data := await from_windows.read(65536):
                await browser.send_bytes(data)

        tasks = [asyncio.create_task(work()) for work in (tell_someone_watches, browser_to_windows, windows_to_browser)]
        try:
            await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        finally:
            for task in tasks:
                task.cancel()
            to_windows.close()
            try:
                await browser.close()
            except Exception:
                pass

    return router
