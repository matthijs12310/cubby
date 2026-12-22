"""Connecting a server to playit.gg, which gives it a join address that never changes.

The steps: you approve Cubby on playit.gg ("claim"), we get a key, make a tunnel with it, and wait for its address.
The page asks check() again and again until it is done. The calls to playit.gg itself are in servers/playit.py.
"""

import asyncio
import time

from servers import playit

from .server_settings import forget_playit, kind_of

PENDING = {"step": "pending", "problem": ""}
CLAIM_SECONDS = 300
LOCK_SECONDS = 60


class PlayitSetup:
    def __init__(self, cubby):
        self.cubby = cubby

    # ---- what the buttons do

    async def connect(self, server_id: str, config: dict) -> dict:
        if not config.get("playit_secret"):
            code = playit.new_code()
            await self.cubby.state.put(f"mc_claim:{server_id}", {"code": code, "at": time.time()})
            self.cubby.in_background(self._keep_claim_alive(server_id, code))
        return await self.check(server_id, config, try_again=True)

    async def cancel(self, server_id: str, config: dict) -> dict:
        await self.cubby.state.pop(f"mc_claim:{server_id}")
        return await self.check(server_id, config)

    async def disconnect(self, server_id: str, config: dict) -> dict:
        await self.cubby.state.pop(f"mc_claim:{server_id}")
        await self.cubby.state.pop(f"mc_playit_hello:{server_id}")
        await self.remove_tunnel(config)
        await self._save(server_id, forget=True, address="modal")
        await self._tell_running_server(server_id, "")
        return {"step": "off"}

    async def remove_tunnel(self, config: dict) -> None:
        """Only the tunnel that Cubby made."""
        if config.get("playit_secret") and config.get("playit_tunnel"):
            try:
                await playit.delete_tunnel(config["playit_secret"], config["playit_tunnel"])
            except Exception as error:
                print(f"[mc] playit tunnel not deleted: {error!r}", flush=True)

    async def check(self, server_id: str, config: dict, try_again: bool = False) -> dict:
        """Goes one step further, and tells which step it is."""
        claim = await self.cubby.read(f"mc_claim:{server_id}")
        if claim:
            key, answer = await self._check_claim(server_id, claim["code"])
            if not key:
                return answer
            saved = await self._save(server_id, forget=True, playit_secret=key, address="playit")
            config = saved or config
            await self.cubby.state.pop(f"mc_claim:{server_id}")

        key = config.get("playit_secret")
        if not key:
            return {"step": "off"}
        try:
            tunnel = await playit.find_tunnel(key, kind_of(config))
        except playit.PlayitError as error:
            if error.bad_key:
                return {"step": "bad_key", "problem": "playit.gg does not accept this key any more. Disconnect and connect again."}
            return {"step": "problem", "problem": f"playit.gg answered: {error.code}"}

        if not tunnel["id"] and (try_again or not config.get("playit_problem")):
            problem = await self._make_tunnel(server_id, config, try_again)
            if not problem:
                return PENDING
            config = await self._save(server_id, playit_problem=problem) or config
        if tunnel["address"]:
            if tunnel["address"] != config.get("playit_address") or config.get("playit_problem"):
                await self._save(server_id, playit_address=tunnel["address"], playit_problem="")
            live = await self._tell_running_server(server_id, key, tunnel["address"])
            return {"step": "ready", "address": tunnel["address"], "problem": tunnel["problem"], "live": live}
        if tunnel["id"]:
            return PENDING
        return {"step": "problem", "problem": config.get("playit_problem") or "No tunnel yet."}

    # ---- the steps

    async def _check_claim(self, server_id: str, code: str) -> tuple[str, dict]:
        """Did you approve it on playit.gg? Gives the key, or what the page shows instead."""
        waiting = {"step": "waiting", "url": playit.claim_url(code), "code": code}
        problem = ""
        try:
            step = await playit.claim_step(code)
            if step == "UserAccepted":
                return await playit.claim_key(code), {}
            if step == "UserRejected":
                problem = "You did not approve it on playit.gg."
        except playit.PlayitError as error:
            if error.code in ("CodeExpired", "CodeNotFound", "InvalidCode"):
                problem = "The link is too old. Connect again."
        if not problem:
            return "", waiting
        await self.cubby.state.pop(f"mc_claim:{server_id}")
        return "", {"step": "off", "problem": problem}

    async def _make_tunnel(self, server_id: str, config: dict, try_again: bool) -> str:
        """Gives the problem, or "" when it is on its way."""
        lock = f"mc_playit_lock:{server_id}"  # one maker at a time: the dashboard can run on several machines
        if not await self.cubby.state.put(lock, time.time(), skip_if_exists=True):
            if time.time() - float(await self.cubby.read(lock, 0) or 0) > LOCK_SECONDS:
                await self.cubby.state.pop(lock)  # left behind by a machine that stopped
            return ""
        try:
            tunnel_id = await playit.create_tunnel(config["playit_secret"], config["name"], kind_of(config))
            await self._save(server_id, playit_tunnel=tunnel_id, playit_problem="")
            await self.cubby.state.pop(f"mc_playit_hello:{server_id}")  # the short run can stop
            return ""
        except playit.PlayitError as error:
            if error.code == "AgentVersionTooOld" and await self._say_hello(server_id, try_again):
                await self._save(server_id, playit_problem="")
                return ""
            return playit.CREATE_ERRORS.get(error.code) or f"The tunnel could not be made ({error.code})."
        finally:
            await self.cubby.state.pop(lock)

    async def _say_hello(self, server_id: str, try_again: bool) -> bool:
        """playit.gg makes no tunnel for a program that never ran. So run it shortly, without Minecraft.
        False: that took too long."""
        hello = f"mc_playit_hello:{server_id}"
        since = float(await self.cubby.read(hello, 0) or 0)
        if not since or try_again:
            since = time.time()
            await self.cubby.state.put(hello, since)
            await self.cubby.modal.world_tool.spawn.aio(server_id, "", "playit")
        if time.time() - since < playit.HELLO_S + 20:
            return True
        await self.cubby.state.pop(hello)
        return False

    async def _keep_claim_alive(self, server_id: str, code: str) -> None:
        """playit.gg shows "waiting for agent" until someone asks about the claim, again and again. The page does that
        too, but a phone stops a page in the background, exactly while you are on playit.gg."""
        end = time.time() + CLAIM_SECONDS
        while time.time() < end:
            await asyncio.sleep(2)
            claim = await self.cubby.read(f"mc_claim:{server_id}")
            if not claim or claim.get("code") != code:
                return
            try:
                if await playit.claim_step(code) in ("UserAccepted", "UserRejected"):
                    return  # the next check() of the page takes the key
            except playit.PlayitError:
                return
            except Exception:
                pass  # network: ask again

    # ---- saving

    async def _save(self, server_id: str, forget: bool = False, **changes) -> dict | None:
        """None: the server is deleted in the meantime."""
        async with self.cubby.lock:
            servers = await self.cubby.servers_to_change()
            if server_id not in servers:
                return None
            if forget:
                forget_playit(servers[server_id])
            servers[server_id].update(changes)
            await self.cubby.state.put("mc_servers", servers)
            return servers[server_id]

    async def _tell_running_server(self, server_id: str, key: str, address: str = "") -> str:
        """Gives a running server the new key (or none), so it does not need a restart.
        "live": it works now. "next": from the next start. "": the server is off."""
        run = await self.cubby.runs.find_alive(server_id)
        if not run or not run.get("api_host"):
            return ""
        started_with = run.get("cfg") or {}
        same_key = (started_with.get("playit_secret") or "") == key
        if same_key and (started_with.get("address") == "playit") == bool(key):
            return "live"
        try:
            answer = await self.cubby.runs.call(run, "POST", "/api/playit", {"secret": key, "address": address})
        except Exception:
            return "next"
        if answer.status_code != 200:
            return "next"
        await self.cubby.power.remember_settings(
            server_id, run, {"playit_secret": key, "address": "playit" if key else "modal"})
        return "live"
