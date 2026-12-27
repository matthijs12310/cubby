"""What the page shows about a Minecraft server: status, progress, players and join address."""

import time

from servers import software
from servers.mc_host import bedrock_address, joins

from .server_settings import FOR_A_NEW_WORLD, default_properties, kind_of, with_defaults

STOPPED = {"status": "stopped", "step": "Stopped", "players": [], "join": None}
STARTS_AGAIN = {**STOPPED, "status": "preparing", "step": "Starting again", "progress": 0.02}
ALMOST_STOPPED = {"status": "stopping", "step": "Almost done", "progress": 0.95}
DAY = 86400


class ServerStatus:
    def __init__(self, cubby):
        self.cubby = cubby
        self._fast_start_asked: set = set()

    async def of(self, server_id: str, config: dict) -> dict:
        runs = self.cubby.runs
        run = await runs.find(server_id, recent=True)
        if not run:
            return self._no_machine(server_id)
        moved = _moved(run)
        base = {**STOPPED, "moved": moved} if moved else dict(STOPPED)
        started_at = run.get("started_at")

        if run.get("interrupting"):  # Modal needs the machine for something else
            if await runs.is_alive(run):
                return {**base, "status": "restarting", "step": "Modal is moving this server", "started_at": started_at}
            await runs.forget(server_id)
            return {**self._no_machine(server_id), "moved": None}

        try:
            answer = await runs.call(run, "GET", "/api/state", timeout=4.0)
            if answer.status_code == 200:
                return self._from_supervisor(server_id, config, run, answer.json(), moved)
        except Exception:
            pass

        # The supervisor does not answer: the machine is starting, closing or gone.
        if not await runs.is_alive(run):
            await runs.forget(server_id)
            return {**self._no_machine(server_id), "moved": None}
        if runs.stopping.get(server_id) == run["token"]:
            return {**base, **ALMOST_STOPPED, "started_at": started_at}
        has_machine = bool(run.get("api_host"))
        return {
            **base,
            "status": "preparing",
            "step": "Booting container" if has_machine else "Waiting for a machine",
            "progress": 0.15 if has_machine else 0.05,
            "join": join_addresses(run, config),
            "started_at": started_at,
        }

    def _no_machine(self, server_id: str) -> dict:
        if why := self.cubby.power.did_not_restart.get(server_id):
            return {**STOPPED, "status": "error", "step": "Start failed", "error": why}
        return dict(STARTS_AGAIN if self.cubby.end_of_run.is_restarting(server_id) else STOPPED)

    def _from_supervisor(self, server_id: str, config: dict, run: dict, status: dict, moved: dict | None) -> dict:
        if status.get("status") in ("stopping", "stopped"):
            self.cubby.runs.stopping[server_id] = run["token"]
        if status.get("status") == "stopped":  # the machine is still closing: Start would do nothing yet
            status.update(ALMOST_STOPPED)
        if status.get("fast_need"):
            self._prepare_fast_start(status["fast_need"])

        status["join"] = join_addresses(run, config)
        if "minekube" in status:  # the name that is really loaded. Older supervisors don't tell.
            loaded = status["minekube"]
            is_right = loaded and loaded == config.get("minekube_name")
            status["join"]["minekube"] = f"{loaded}.play.minekube.net" if is_right else None
        if status.get("bedrock") and status["bedrock"] == bedrock_address(config):
            status["join"]["bedrock"] = status["bedrock"].split(":")[0]
        status["changed"] = changed_settings(run, config, status)
        status["stale"] = needs_restart(status["changed"], status)
        if status.get("address_problem"):
            status["join"]["minekube"] = None
        status["started_at"] = run.get("started_at")
        status["moved"] = moved
        return status

    def _prepare_fast_start(self, need: dict) -> None:
        """This server runs a version without fast start files. Make them once, for the next start."""
        key = f"mc_fast:{str(need.get('key'))[:100]}"
        function = self.cubby.modal.prepare_fast_start
        if function is None or key in self._fast_start_asked or need.get("kind") not in software.KINDS:
            return
        self._fast_start_asked.add(key)

        async def ask():
            try:
                is_first = await self.cubby.state.put(key, time.time(), skip_if_exists=True)
                if not is_first:
                    if time.time() - float(await self.cubby.read(key, 0) or 0) < DAY:
                        return  # being made, or it failed today
                    await self.cubby.state.put(key, time.time())
                await function.spawn.aio(need["kind"], str(need["version"]))
            except Exception as error:
                print(f"[mc] no fast start files: {error!r}", flush=True)

        self.cubby.in_background(ask())


def _moved(run: dict) -> dict | None:
    """Did Modal move this server to another machine?"""
    if not run.get("interruptions"):
        return None
    return {
        "count": run["interruptions"],
        "at": run.get("interrupted_at"),
        "saved": bool(run.get("world_saved")),
        "now": bool(run.get("interrupting")),
    }


def join_addresses(run: dict, config: dict) -> dict:
    """The addresses that work now. playit and Minekube only work if they were on at the start of this run."""
    started_with = run.get("cfg") or {}
    join = {"modal": None, "playit": None, "minekube": None, "bedrock": None}
    if run.get("join_host"):
        join["modal"] = f"{run['join_host']}:{run['join_port']}"
    if started_with.get("address") == "playit" and started_with.get("playit_secret") == config.get("playit_secret"):
        join["playit"] = config.get("playit_address") or None
    if started_with.get("address") == "minekube" and started_with.get("minekube_name") == config.get("minekube_name"):
        join["minekube"] = f"{config['minekube_name']}.play.minekube.net"
    return join


NEEDS_ANOTHER_MACHINE = ("kind", "ram_mb", "cpu", "cpu_min", "mode", "max_hours")  # and "plugins": only a new machine sees new files


def changed_settings(run: dict, config: dict, status: dict) -> list[str]:
    """The settings that were changed, and that the running server does not use yet. The page has their names, see
    frontend/src/server/restart-names.js."""
    started_with = with_defaults(run.get("cfg") or {})
    changed = [key for key in (*NEEDS_ANOTHER_MACHINE[1:], "version", "idle_min") if started_with.get(key) != config.get(key)]
    if (config.get("plugins_at") or 0) > max(started_with.get("plugins_at") or 0, run.get("interrupted_at") or 0):
        changed.append("plugins")
    if kind_of(started_with) != kind_of(config):
        changed.insert(0, "kind")  # another kind also has other game settings, so those don't count
    else:
        before, now = _game_settings(started_with), _game_settings(config)
        changed += [key for key in {**now, **before} if before.get(key) != now.get(key)]
    if _joins(started_with) != _joins(config):
        changed.append("joins")
    if bool(started_with.get("gate_token")) != bool(config.get("gate_token")):
        changed.append("join_to_start")
    # What it really loaded. playit.gg can be connected to a running server, but Geyser only comes in at a start.
    has_loaded = status.get("status") == "running" and "bedrock" in status  # older supervisors don't tell
    if (status["bedrock"] if has_loaded else bedrock_address(started_with)) != bedrock_address(config):
        changed.append("bedrock")
    if config.get("address") == "minekube" and not status["join"]["minekube"]:
        changed.append("address")
    return changed


def needs_restart(changed: list[str], status: dict) -> str:
    """"minecraft": restarting only Minecraft is enough. "all": it needs another machine, so a stop and a start.
    "": nothing changed."""
    if not changed:
        return ""
    # Older supervisors can only stop and start. With Bedrock that is quicker, see ServerPower.restart().
    # And they can't take the key of a new Minekube name.
    if "address" in changed and not status.get("takes_minekube_key"):
        return "all"
    if status.get("bedrock") != "" or any(key in (*NEEDS_ANOTHER_MACHINE, "plugins") for key in changed):
        return "all"
    return "minecraft"


def _joins(config: dict) -> dict:
    """Which other versions can join, without what is off."""
    return {key: value for key, value in joins(config).items() if value}


def _game_settings(config: dict) -> dict:
    """What counts as a change. The whitelist changes at once, and the seed is only for a new world."""
    properties = {**default_properties(config), **(config.get("props") or {})}
    return {key: value for key, value in properties.items()
            if key not in ("white-list", *FOR_A_NEW_WORLD) and value not in (False, "", None)}
