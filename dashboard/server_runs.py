"""A "run" is one Minecraft server that is on: its machine on Modal, and how to talk to it.

There are two types of machine. "flex" is a Modal Function: cheap, but Modal can move it (see servers/mc_host.py).
"steady" is a Modal Sandbox: 3 times the price, and never moved. On both runs the supervisor
(servers/mc_supervisor.py), which starts Minecraft and answers our questions.
"""

import asyncio
import time

import httpx
import modal
from fastapi.responses import JSONResponse

from .errors import ApiError


class ServerRuns:
    def __init__(self, cubby):
        self.cubby = cubby
        self.stopping: dict = {}  # server id -> the token of the run that is stopping
        self._http: httpx.AsyncClient | None = None

    # ---- finding

    async def find(self, server_id: str, recent: bool = False) -> dict | None:
        """What is saved about the run. The machine itself can be gone already."""
        read = self.cubby.read_recent if recent else self.cubby.read
        run = await read(f"mc_run:{server_id}")
        if not isinstance(run, dict):
            return None
        if not run.get("run_id"):  # a Sandbox: its addresses are in the run
            return run

        def is_of_this_run(addresses) -> bool:
            return isinstance(addresses, dict) and addresses.get("run_id") == run["run_id"]

        addresses = await read(f"mc_net:{server_id}")
        if recent and not (is_of_this_run(addresses) and addresses.get("api_host")):
            addresses = await self.cubby.read(f"mc_net:{server_id}")  # starting: they can be there any moment
        return {**run, **addresses} if is_of_this_run(addresses) else run

    async def find_alive(self, server_id: str) -> dict | None:
        """The run, if its machine is still there. A run without a machine is removed."""
        run = await self.find(server_id)
        if run and await self.is_alive(run):
            return run
        if run:
            await self.forget(server_id)
        return None

    async def find_working(self, server_id: str) -> dict | None:
        """The run of a server that is really on.

        After an error, or at the very end of Stop, Minecraft is off but its machine stays a moment, so the page can
        read why. Nothing is lost then, so this ends that machine now."""
        run = await self.find_alive(server_id)
        if not run:
            return None
        try:
            answer = await self.call(run, "GET", "/api/state", timeout=4.0)
            minecraft_is_off = answer.status_code == 200 and answer.json().get("status") in ("error", "stopped")
        except Exception:
            minecraft_is_off = False  # it does not answer: starting, or closing by itself
        if not minecraft_is_off:
            return run
        await self.end(server_id, run)
        for _ in range(20):
            if not await self.is_alive(run):
                break
            await asyncio.sleep(0.5)
        return None

    async def is_alive(self, run: dict) -> bool:
        if run.get("run_id"):
            if not run.get("call_id"):
                return time.time() - run["started_at"] < 60  # being started right now
            try:
                await modal.FunctionCall.from_id(run["call_id"]).get.aio(timeout=0)
            except TimeoutError:
                return True  # no result yet, so it still runs
            except Exception:
                pass
            return False
        try:
            sandbox = await modal.Sandbox.from_id.aio(run["sandbox_id"])
            return (await sandbox.poll.aio()) is None
        except Exception:
            return False

    # ---- talking

    async def call(self, run: dict, method: str, path: str, body: dict | None = None, timeout: float = 6.0) -> httpx.Response:
        """Asks the supervisor on the machine."""
        if not run.get("api_host"):
            raise RuntimeError("still waiting for a machine")
        port = run.get("api_port", 443)
        url = f"https://{run['api_host']}{'' if port == 443 else f':{port}'}{path}"
        headers = {"Authorization": f"Bearer {run['token']}"}
        if not self._http:  # one client for all calls, so not every question starts with a new handshake
            self._http = httpx.AsyncClient(limits=httpx.Limits(max_keepalive_connections=20, keepalive_expiry=60))
        try:
            return await self._http.request(method, url, json=body, timeout=timeout, headers=headers)
        except httpx.RemoteProtocolError:  # the other side closed the old connection just now
            if method != "GET":
                raise
            return await self._http.request(method, url, timeout=timeout, headers=headers)

    async def pass_on(self, server_id: str, method: str, path: str, body: dict | None = None, timeout: float = 6.0):
        """Gives a question of the page to the supervisor, and its answer back to the page."""
        run = await self.find(server_id)
        if not run:
            raise ApiError("Server is not running", 409)
        return await self.answer_of(run, method, path, body, timeout)

    async def answer_of(self, run: dict, method: str, path: str, body: dict | None = None, timeout: float = 6.0):
        try:
            answer = await self.call(run, method, path, body, timeout)
            return JSONResponse(answer.json(), status_code=answer.status_code)
        except Exception as error:
            raise ApiError(f"Server is not answering: {str(error)[:120]}", 502) from error

    # ---- ending

    async def forget(self, server_id: str) -> None:
        await self.cubby.state.pop(f"mc_run:{server_id}")
        await self.cubby.state.pop(f"mc_net:{server_id}")

    async def end(self, server_id: str, run: dict) -> None:
        """Ends the machine at once. The world is not saved again."""
        await self.forget(server_id)  # first, so a moved server does not start again
        try:
            if run.get("call_id"):
                await modal.FunctionCall.from_id(run["call_id"]).cancel.aio(terminate_containers=True)
            elif run.get("sandbox_id"):
                sandbox = await modal.Sandbox.from_id.aio(run["sandbox_id"])
                await sandbox.terminate.aio()
        except Exception as error:
            print(f"[mc] end {server_id}: {error!r}", flush=True)
