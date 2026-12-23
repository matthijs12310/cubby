"""Move everything to another Modal account: the codes, and what the page shows. The work is in servers/move.py."""

import asyncio
import base64
import json
import re
import secrets
import time

import httpx
import modal
from modal.volume import FileEntryType

from servers import move

from .errors import ApiError

CODE_SECONDS = 30 * 60
SIZE_SECONDS = 5 * 60
NEW_ICON_DAYS = 30
CODE_START = "cubby-"
OUR_ADDRESS = re.compile(r"https://[a-z0-9.-]{1,200}\.modal\.run")


class Moving:
    def __init__(self, cubby):
        self.cubby = cubby
        self._fixing = False
        self._size = (float("-inf"), 0)  # when we looked, and what we found

    # ---- the old Cubby

    async def size(self) -> int:
        """Bytes of everything that goes along. With many worlds it takes some seconds, so we keep it for a while."""
        looked_at, size = self._size
        if time.monotonic() - looked_at > SIZE_SECONDS:
            entries = await self.cubby.volume.listdir.aio("/", recursive=True)
            size = sum(entry.size for entry in entries
                       if entry.type == FileEntryType.FILE and entry.path.strip("/").split("/")[0] not in move.MADE_AGAIN)
            self._size = (time.monotonic(), size)
        return size

    async def make_code(self) -> str:
        servers = await self.cubby.servers_to_change()
        if not servers:
            raise ApiError("There are no servers to move.")
        runs = await asyncio.gather(*[self.cubby.runs.find_working(server_id) for server_id in servers])
        if on := [config["name"] for config, run in zip(servers.values(), runs) if run]:
            raise ApiError(f"Stop this server first: {', '.join(on)}", 409)
        url = await self.cubby.modal.send_files.get_web_url.aio()
        code = secrets.token_urlsafe(24)
        await self.cubby.state.pop("move_out")
        await self.cubby.state.put("move_code", {"hash": move.hash_of(code), "until": time.time() + CODE_SECONDS})
        return CODE_START + base64.urlsafe_b64encode(json.dumps([url, code]).encode()).decode().rstrip("=")

    async def stop_sending(self) -> None:
        """Also after the move: then this Cubby can use its servers again."""
        await self.cubby.state.pop("move_code")
        await self.cubby.state.pop("move_out")

    async def moved_to(self, recent: bool = True) -> str | None:
        """The address of the new Cubby, when everything is there."""
        read = self.cubby.read_recent if recent else self.cubby.read
        out = await read("move_out")
        return out["to"] if out and out["step"] == "done" else None

    async def must_be_here(self, server_id: str) -> None:
        """A world may not be on in two places."""
        out = await self.cubby.read("move_out")
        if not out or server_id not in out["servers"]:
            return
        if out["step"] == "done":
            raise ApiError("This server is on your new Cubby now.", 409)
        if time.time() < out["until"]:
            raise ApiError("This server is moving to another account now.", 409)

    # ---- the new Cubby

    async def look(self, code: str, origin: str) -> None:
        """Uses the code, and saves what there is."""
        url, secret = _read_code(code)
        if await self._is_copying():
            raise ApiError("It is copying already.", 409)
        try:
            async with httpx.AsyncClient(timeout=120, follow_redirects=True) as client:
                answer = await client.post(url + "/begin", json={"code": secret, "to": origin})
            found = answer.json()
        except httpx.HTTPError as error:
            raise ApiError(f"The old Cubby is not answering ({type(error).__name__}).", 502) from error
        except ValueError:
            raise ApiError("The old Cubby gave no good answer. Does that account still have credit?", 502) from None
        if answer.status_code != 200:
            raise ApiError(str(found.get("detail") or "The old Cubby gave no good answer.")[:200])
        await self.cubby.state.pop("move_in_at")
        await self.cubby.state.put("move_in", {"step": "ready", "url": url, "secret": found.pop("secret"), "what": found})

    async def start(self) -> None:
        saved = await self.cubby.read("move_in")
        if not saved or saved["step"] not in ("ready", "error"):
            raise ApiError("There is nothing to move.")
        here = await self.cubby.servers()
        if both := [server["name"] for server in saved["what"]["servers"] if server["id"] in here]:
            raise ApiError(f"This Cubby already has: {', '.join(both)}. Delete it here first.")
        if saved["step"] == "ready":  # nothing is copied yet, so such a folder is an old one of yours
            for server in saved["what"]["servers"]:
                if await self.cubby.list_folder(f"/servers/{server['id']}"):
                    raise ApiError(f"There is an old folder servers/{server['id']} in Files. Delete it first.")
        await self.cubby.state.put("move_in", {**saved, "step": "copying", "problem": ""})
        call = await self.cubby.modal.receive_files.spawn.aio()
        now = await self.cubby.read("move_in")
        if now and now["step"] == "copying":
            await self.cubby.state.put("move_in", {**now, "call_id": call.object_id})

    async def stop_receiving(self) -> None:
        """Stops it, and deletes what is half here. After the move it only clears the page."""
        saved = await self.cubby.state.pop("move_in")
        await self.cubby.state.pop("move_in_at")
        if not saved or saved["step"] == "done":
            return
        if saved.get("call_id"):
            try:
                await modal.FunctionCall.from_id(saved["call_id"]).cancel.aio(terminate_containers=True)
            except Exception as error:
                print(f"[move] stop: {error!r}", flush=True)
        self.cubby.in_background(self._clean_up(saved))

    async def _clean_up(self, saved: dict) -> None:
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                await client.post(saved["url"] + "/stop", headers={"Authorization": f"Bearer {saved['secret']}"})
        except httpx.HTTPError as error:
            print(f"[move] the old Cubby does not know that it stopped: {error!r}", flush=True)
        if saved["step"] == "ready":
            return
        here = await self.cubby.servers_to_change()
        for server in saved["what"]["servers"]:
            if server["id"] in here:
                continue
            try:
                await self.cubby.volume.remove_file.aio(f"/servers/{server['id']}", recursive=True)
            except Exception:
                pass  # it was not there yet

    async def _is_copying(self) -> bool:
        saved = await self.cubby.read("move_in")
        return bool(saved) and saved["step"] == "copying"

    async def needs_new_icon(self) -> bool:
        """Everything came here not long ago, so the icon on a phone still opens the old Cubby."""
        return time.time() - float(await self.cubby.read_recent("moved_here", 0) or 0) < NEW_ICON_DAYS * 24 * 3600

    # ---- the page

    async def status(self, host: str) -> dict:
        """`host`: the address you use Cubby on. No secrets in here: this goes to the page."""
        code, out, saved, at = await asyncio.gather(*[
            self.cubby.read(key) for key in ("move_code", "move_out", "move_in", "move_in_at")])
        now = time.time()
        sending = {"step": "start"}
        if out and out["step"] == "done":
            sending = {"step": "done", "to": out["to"]}
        elif out and now < out["until"]:
            sending = {"step": "copying"}
        elif code and now < code["until"]:
            sending = {"step": "code"}
        receiving = {"step": "start"}
        if saved:
            if saved["step"] == "copying":
                saved = await self._look_if_it_broke(saved)
            receiving = {"step": saved["step"], "what": saved["what"], "problem": saved.get("problem") or "", "at": at}
            if saved["step"] == "done" and saved.get("railway") and not self._fixing:
                self._fixing = True
                self.cubby.in_background(self._fix_railway(saved, host))
        return {"ok": True, "sending": sending, "receiving": receiving}

    async def _look_if_it_broke(self, saved: dict) -> dict:
        """The function writes its own problems down. But Modal can also stop it."""
        if not saved.get("call_id"):
            return saved
        try:
            await modal.FunctionCall.from_id(saved["call_id"]).get.aio(timeout=0)
        except TimeoutError:
            return saved  # it still works
        except Exception as error:
            problem = f"Modal stopped the copying ({type(error).__name__}). Try again."
        else:
            problem = "The copying stopped. Try again."
        now = await self.cubby.read("move_in") or saved
        if now["step"] != "copying":
            return now
        broken = {**now, "step": "error", "problem": problem}
        await self.cubby.state.put("move_in", broken)
        return broken

    async def _fix_railway(self, saved: dict, host: str) -> None:
        """The listeners of join to start still call the old dashboard."""
        from .routes.join_to_start import connect_listener

        try:
            for server_id in saved["railway"]:
                try:
                    await connect_listener(self.cubby, server_id, host)
                except ApiError as error:  # its settings have a button to repair it
                    print(f"[move] Railway for {server_id}: {error.message}", flush=True)
            now = await self.cubby.read("move_in")
            if now:
                await self.cubby.state.put("move_in", {**now, "railway": []})
        finally:
            self._fixing = False


def _read_code(code: str) -> tuple[str, str]:
    try:
        text = re.sub(r"\s", "", code).removeprefix(CODE_START)
        url, secret = json.loads(base64.urlsafe_b64decode(text + "=" * (-len(text) % 4)))
        assert isinstance(secret, str) and OUR_ADDRESS.fullmatch(url)
        return url, secret
    except Exception:
        raise ApiError("This is not a code of Cubby. Copy it again.") from None
