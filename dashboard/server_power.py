"""Start, restart and stop a Minecraft server."""

import asyncio
import json
import secrets
import time

import modal

from servers import desktops, mc_host

from .errors import ApiError, NoAnswer
from .server_settings import EXTRA_MEMORY_MB, kind_of

SUPERVISOR_PORT = 8080
MINECRAFT_PORT = 25565
LONGEST_STOP_S = 900  # a big world takes a while to save
# What a running server takes over when only Minecraft restarts.
RESTART_SETTINGS = ("props", "address", "minekube_name", "minekube_key", "playit_secret", "playit_address", "playit_tunnel", "version", "idle_min", "gate_token", "restart_at_end", "mods",
                    "bedrock", "playit_bedrock_address", "joins")


class ServerPower:
    def __init__(self, cubby):
        self.cubby = cubby
        self._waiting_to_start: dict = {}  # server id -> the task that starts it again after a stop
        self.did_not_restart: dict[str, str] = {}  # server id -> why it did not start again. The page shows it.

    # ---- start

    async def start(self, server_id: str) -> dict:
        await self._wait_for_bedrock_address(server_id)
        async with self.cubby.lock:
            config = await self.cubby.server(server_id)
            await self.cubby.moving.must_be_here(server_id)
            self.cubby.must_not_restore(server_id)
            if await self.cubby.runs.find_working(server_id):
                return {"ok": True, "already": True}
            if config.get("draft"):
                raise ApiError("Finish creating this server first.", 409)
            if config.get("address") == "playit" and not config.get("playit_secret"):
                raise ApiError("Connect playit.gg in the server settings, or use the Modal address.")

            if kind_of(config) == "bedrock" and not mc_host.bedrock_address(config):
                raise ApiError("Connect playit.gg in the server settings first. Bedrock players can only join through it.")

            await self.cubby.playit.must_be_free(server_id, config)
            self.cubby.in_background(self.cubby.playit.open_ports(server_id, config))

            await self._add_mods(server_id, config)
            run = {"token": secrets.token_urlsafe(24), "started_at": time.time(), "cfg": config,
                   "home": await self.cubby.end_of_run.home()}
            if icon := await self.cubby.pictures.for_minecraft(server_id, config):
                run["icon"] = icon
            size = {
                # (reserved, max). Reserved is always paid, the rest only while it is used.
                "cpu": (config["cpu_min"], config["cpu"]),
                "memory": int(config["ram_mb"]) + EXTRA_MEMORY_MB,
                # The supervisor stops the server at max_hours, or later when you give it more time. Modal can't change
                # this on a running machine, so it is always the most that Modal allows.
                "timeout": mc_host.MODAL_LIMIT_S,
            }
            try:
                if config["mode"] == "flex":
                    await self._start_function(server_id, run, size)
                else:
                    await self._start_sandbox(server_id, run, size)
                await self.cubby.state.put(f"mc_run:{server_id}", run)
            except Exception as error:
                try:
                    await self.cubby.runs.end(server_id, run)  # there can be a machine already
                except Exception as other:
                    print(f"[mc] {server_id}: {other!r}", flush=True)
                raise ApiError(f"Could not start the server: {str(error)[:200]}", 502) from error
            self.did_not_restart.pop(server_id, None)
        return {"ok": True}

    async def _wait_for_bedrock_address(self, server_id: str) -> None:
        """playit.gg makes it in some seconds. Without it Bedrock players can only join after a restart."""
        for _ in range(8):
            config = (await self.cubby.servers()).get(server_id) or {}
            if config.get("address") != "playit" or not mc_host.uses_bedrock(config) or config.get("playit_bedrock_address"):
                return
            try:
                answer = await self.cubby.playit.check_server(server_id, config)
            except Exception:
                return
            if answer["step"] not in ("pending", "ready") or answer.get("bedrock_step") == "problem":
                return
            await asyncio.sleep(1.5)

    async def _add_mods(self, server_id: str, config: dict) -> None:
        """tModLoader gets its mods when it starts, so it has to know which ones."""
        if kind_of(config) == "tmodloader":
            config["mods"] = list(await self.cubby.read(f"mc_plugins:{server_id}", {}) or {})

    async def _start_function(self, server_id: str, run: dict, size: dict) -> None:
        run["run_id"] = secrets.token_hex(8)
        await self.cubby.state.pop(f"mc_net:{server_id}")
        await self.cubby.state.put(f"mc_run:{server_id}", run)  # the function reads its settings from here
        function = self.cubby.modal.run_minecraft.with_options(**size)
        call = await function.spawn.aio(server_id, run["run_id"])
        run["call_id"] = call.object_id

    async def _start_sandbox(self, server_id: str, run: dict, size: dict) -> None:
        idle_minutes = int(run["cfg"]["idle_min"])
        app = await modal.App.lookup.aio(desktops.state_dict_app_name(), create_if_missing=True)
        sandbox = await modal.Sandbox.create.aio(
            "python3", "-c", mc_host.supervisor_packed(),
            app=app,
            image=self.cubby.modal.minecraft_image,
            env=mc_host.build_env(server_id, run),
            volumes={"/data": self.cubby.volume},
            region=self.cubby.region or None,
            # In case the supervisor hangs: Modal stops the machine when nobody is connected.
            idle_timeout=idle_minutes * 60 + 1200 if idle_minutes > 0 else None,
            encrypted_ports=[SUPERVISOR_PORT],
            unencrypted_ports=[MINECRAFT_PORT],
            **size,
        )
        run["sandbox_id"] = sandbox.object_id
        tunnels = await sandbox.tunnels.aio(timeout=60)
        run["api_host"], run["api_port"] = tunnels[SUPERVISOR_PORT].tls_socket
        run["join_host"], run["join_port"] = tunnels[MINECRAFT_PORT].tcp_socket

    # ---- restart

    async def restart(self, server_id: str):
        """Starts again with the settings of now. If possible only Minecraft, on the same machine."""
        config = (await self.cubby.servers()).get(server_id)
        run = await self.cubby.runs.find(server_id)
        if not config or not run:
            raise ApiError("The server is not running.", 409)
        await self.cubby.playit.must_be_free(server_id, config)
        self.cubby.in_background(self.cubby.playit.open_ports(server_id, config))
        await self._add_mods(server_id, config)
        icon = await self.cubby.pictures.for_minecraft(server_id, config)
        settings = mc_host.build_env(server_id, {**run, "cfg": config, "icon": icon})
        status = await self.cubby.status.of(server_id, config)
        # Linux keeps the Bedrock port closed for a minute after a stop. Another machine is ready sooner.
        if status.get("stale") == "all" or status.get("bedrock"):
            return await self._stop_and_start(server_id, run)

        answer = await self.cubby.runs.answer_of(run, "POST", "/api/restart", {
            "version": settings["MC_VERSION"],
            "mods": config.get("mods") or [],
            "idle_min": settings["MC_IDLE_MIN"],
            "props": json.loads(settings["MC_PROPS"]),
            "address": settings["MC_ADDRESS"],
            "name": settings.get("CONNECT_ENDPOINT", ""),
            "minekube_key": settings.get("MC_MINEKUBE_KEY", ""),
            "secret": settings.get("PLAYIT_SECRET", ""),
            "bedrock": settings["MC_BEDROCK"],
            "joins": json.loads(settings["MC_JOINS"]),
            "icon": settings["MC_ICON"],
            "icon_is_own": bool(settings["MC_ICON_IS_OWN"]),
        })
        if answer.status_code == 200:
            await self.remember_settings(server_id, run, {key: config.get(key) for key in RESTART_SETTINGS})
        return answer

    async def remember_settings(self, server_id: str, run: dict, settings: dict) -> None:
        """The running server uses these settings now. If Modal moves it, it starts with them too."""
        async with self.cubby.lock:
            saved = await self.cubby.read(f"mc_run:{server_id}")
            if isinstance(saved, dict) and saved.get("token") == run.get("token"):
                saved["cfg"] = {**(saved.get("cfg") or {}), **settings}
                await self.cubby.state.put(f"mc_run:{server_id}", saved)

    async def more_time(self, server_id: str):
        """One hour more until the longest run is over."""
        run = await self.cubby.runs.find(server_id)
        if not run:
            raise ApiError("The server is not running.", 409)
        answer = await self.cubby.runs.answer_of(run, "POST", "/api/more-time")
        if answer.status_code == 200:  # if Modal moves the server, it keeps this time
            async with self.cubby.lock:
                saved = await self.cubby.read(f"mc_run:{server_id}")
                if isinstance(saved, dict) and saved.get("token") == run.get("token"):
                    await self.cubby.state.put(f"mc_run:{server_id}", {**saved, "deadline": json.loads(answer.body)["deadline"]})
        return answer

    async def _stop_and_start(self, server_id: str, run: dict) -> dict:
        try:
            await self.cubby.runs.call(run, "POST", "/api/stop")
        except Exception as error:
            raise ApiError(f"Server is not answering: {str(error)[:120]}", 502) from error

        async def start_when_stopped():
            why = "It took too long to stop."
            end = time.time() + LONGEST_STOP_S
            while time.time() < end:
                await asyncio.sleep(1.5)
                try:
                    if await self.cubby.runs.find_alive(server_id):
                        continue
                    await self.start(server_id)
                    return
                except NoAnswer as error:
                    why = error.message
                    await asyncio.sleep(5)
                except ApiError as error:
                    why = error.message
                    break
            print(f"[mc] {server_id} did not start again: {why}", flush=True)
            self.did_not_restart[server_id] = f"The server did not start again. {why}"

        self._cancel_waiting_start(server_id)
        self._waiting_to_start[server_id] = asyncio.create_task(start_when_stopped())
        return {"ok": True}

    def _cancel_waiting_start(self, server_id: str) -> None:
        task = self._waiting_to_start.pop(server_id, None)
        if task:
            task.cancel()

    # ---- stop

    async def stop(self, server_id: str, force: bool = False):
        """Saves the world and stops. `force` ends the machine at once."""
        runs = self.cubby.runs
        self._cancel_waiting_start(server_id)
        self.did_not_restart.pop(server_id, None)
        await self.cubby.end_of_run.cancel(server_id)
        run = await runs.find(server_id)
        if not run:
            return {"ok": True}
        if force:
            await runs.end(server_id, run)
            return {"ok": True}
        try:
            answer = await runs.answer_of(run, "POST", "/api/stop")
        except ApiError as error:
            if not await runs.is_alive(run):
                await runs.forget(server_id)
                return {"ok": True}
            raise ApiError(f"Server is not answering ({str(error.__cause__)[:80]}). Use Force stop.", 502) from error
        if answer.status_code == 200:
            runs.stopping[server_id] = run["token"]
        return answer
