"""playit.gg gives servers join addresses that never change. You connect it once, for all servers.

A "connection" is one agent of your playit.gg account: we have its key. A free account has two of them, and four addresses.
What we learned about them:
  - An address belongs to its connection for good. It can go to any server: that server then uses the key.
  - playit.gg sends all players to the machine that used the key last. So two servers that are on need two connections.

What is saved where: the connections in the Dict (mc_playit), and in the settings of each server the key and address it
uses. The addresses themselves are always asked from playit.gg. The calls to it are in servers/playit.py.
"""

import asyncio
import hashlib
import time

from servers import bedrock, playit, software
from servers.mc_host import uses_bedrock

from .errors import ApiError
from .server_settings import forget_playit, kind_of

CLAIM = "mc_playit_claim"
API_KEY = "mc_playit_api_key"
CLAIM_SECONDS = 300
LOCK_SECONDS = 60
FREE_PLACES, PREMIUM_PLACES = 4, 16
TYPES = ("minecraft-java", "terraria", playit.BEDROCK)
PENDING = {"step": "pending", "problem": ""}
NOT_ACCEPTED = "playit.gg does not accept this connection any more. Connect again on the playit page."


def id_of(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()[:12]


def is_main(config: dict, tunnel: dict) -> bool:
    """Is this the address of this server? Older servers did not save which tunnel it is."""
    if config.get("playit_tunnel"):
        return config["playit_tunnel"] == tunnel["id"]
    if tunnel["type"] != playit.tunnel_type(kind_of(config)) or not tunnel["address"]:
        return False
    address = bedrock.host_of(tunnel["address"]) if tunnel["type"] == playit.BEDROCK else tunnel["address"]
    return config.get("playit_address") == address


def uses(config: dict, key: str, tunnel: dict) -> bool:
    if config.get("address") != "playit" or config.get("playit_secret") != key:
        return False
    is_second = kind_of(config) != "bedrock" and uses_bedrock(config) and config.get("playit_bedrock_tunnel") == tunnel["id"]
    return is_second or is_main(config, tunnel)


def user_of(servers: dict, key: str, tunnel: dict) -> str:
    """The id of the server that has this address, or ""."""
    return next((server_id for server_id, config in servers.items() if uses(config, key, tunnel)), "")


class PlayitSetup:
    def __init__(self, cubby):
        self.cubby = cubby

    # ---- the connections

    async def connections(self) -> dict[str, str]:
        """{id: key}, the oldest first. Servers from before 0.18 each had a connection of their own: those are in here too."""
        saved = await self.cubby.read("mc_playit", {}) or {}
        servers = await self.cubby.servers()
        by_age = sorted(servers.values(), key=lambda config: config.get("created_at") or 0)
        keys = {id_of(config["playit_secret"]): config["playit_secret"] for config in by_age if config.get("playit_secret")}
        new = {id_: {"key": key, "at": time.time()} for id_, key in keys.items() if id_ not in saved}
        if new:
            saved = await self._change_connections(new)
        return {id_: connection["key"] for id_, connection in saved.items()}

    async def _change_connections(self, new: dict, remove: str = "") -> dict:
        try:
            saved = await self.cubby.state.get("mc_playit", {})
        except Exception as error:  # saving an empty list would lose the others
            raise ApiError("Modal is not answering. Try again.", 502) from error
        saved = {id_: value for id_, value in {**saved, **new}.items() if id_ != remove}
        await self.cubby.state.put("mc_playit", saved)
        return saved

    async def _key(self, connection_id: str) -> str:
        key = (await self.connections()).get(connection_id)
        if not key:
            raise ApiError("This connection is gone. Reload the page.", 404)
        return key

    async def overview(self) -> dict:
        """Everything the playit page shows."""
        connections = await self.connections()
        servers = await self.cubby.servers()
        users, all_agents, *agents = await asyncio.gather(
            self._users(servers), self._all_agents(), *[self._agent(key) for key in connections.values()])
        shown = []
        for (id_, key), agent in zip(connections.items(), agents):
            shown.append({
                "id": id_,
                "problem": agent["problem"],
                "bad_key": agent["problem"] == NOT_ACCEPTED,
                "used_by": users.get(key, ""),
                "addresses": [{
                    **{name: tunnel[name] for name in ("id", "type", "address", "problem")},
                    "server": user_of(servers, key, tunnel),
                    "fits": [server_id for server_id, config in servers.items() if self._fits(config, key, tunnel)],
                } for tunnel in agent["tunnels"]],
            })
        premium = any(agent["premium"] for agent in agents)
        return {"connections": shown, "premium": premium, "places": PREMIUM_PLACES if premium else FREE_PLACES,
                "agents": self._others(all_agents, agents)}

    # ---- the agents that Cubby does not use, with an API key

    async def _all_agents(self) -> dict:
        """{"has_key", "problem", "all": [...]}"""
        key = await self.cubby.read(API_KEY, "")
        if not key:
            return {"has_key": False, "problem": "", "all": []}
        try:
            return {"has_key": True, "problem": "", "all": await playit.list_agents(key)}
        except playit.PlayitError as error:
            return {"has_key": True, "problem": self._api_key_problem(error), "all": []}
        except Exception:
            return {"has_key": True, "problem": "playit.gg is not answering.", "all": []}

    @staticmethod
    def _api_key_problem(error: playit.PlayitError) -> str:
        if "scope" in error.code.lower() or "permission" in error.code.lower():
            return "This API key may not see and delete agents. Make one with the scopes for agents."
        if error.bad_key:
            return f"playit.gg does not accept this API key ({error.code}). Make another one."
        return f"playit.gg answered: {error.code}"

    @staticmethod
    def _others(all_agents: dict, own: list[dict]) -> dict:
        shown = {"has_key": all_agents["has_key"], "problem": all_agents["problem"], "others": []}
        # An agent of Cubby must never be in this list. A connection that did not answer does not tell which one it is.
        if any("id" not in agent and agent["problem"] != NOT_ACCEPTED for agent in own):
            return {**shown, "problem": shown["problem"] or "A connection is not answering. Try again."}
        ids = {agent.get("id") for agent in own}
        return {**shown, "others": [agent for agent in all_agents["all"] if agent["id"] not in ids]}

    async def save_api_key(self, key: str) -> None:
        if not key or len(key) > 500 or not key.isascii() or not key.isprintable() or " " in key:
            raise ApiError("This is not an API key.")
        try:
            await playit.list_agents(key)
        except playit.PlayitError as error:
            raise ApiError(self._api_key_problem(error)) from error
        await self.cubby.state.put(API_KEY, key)

    async def forget_api_key(self) -> None:
        await self.cubby.state.pop(API_KEY)

    async def delete_agent(self, agent_id: str) -> None:
        agents = (await self.overview())["agents"]
        if agents["problem"]:
            raise ApiError(agents["problem"], 502)
        if agent_id not in {agent["id"] for agent in agents["others"]}:
            raise ApiError("This agent is gone already, or Cubby uses it.", 409)
        try:
            await playit.delete_agent(await self.cubby.read(API_KEY, ""), agent_id)
        except playit.PlayitError as error:
            raise ApiError(self._api_key_problem(error)) from error

    async def _agent(self, key: str) -> dict:
        try:
            return {**await playit.read_agent(key), "problem": ""}
        except playit.PlayitError as error:
            problem = NOT_ACCEPTED if error.bad_key else f"playit.gg answered: {error.code}"
        except Exception:
            problem = "playit.gg is not answering."
        return {"tunnels": [], "premium": False, "problem": problem}

    @staticmethod
    def _fits(config: dict, key: str, tunnel: dict) -> bool:
        """Can this server use this address?"""
        kind = kind_of(config)
        if tunnel["type"] == playit.tunnel_type(kind):
            return True
        # The second address of a Java server. A server uses one connection, so both addresses are of the same one.
        return (tunnel["type"] == playit.BEDROCK and software.can_use_geyser(kind, config["version"])
                and config.get("address") == "playit" and config.get("playit_secret") == key)

    async def remove(self, connection_id: str) -> dict:
        """Deletes its addresses too, or they keep their places in your account. With an API key also its agent.
        {"agent_left": True}: the agent is still there."""
        key = await self._key(connection_id)
        if user := await self.server_that_uses(key):
            raise ApiError(f"Stop {user} first.", 409)
        agent = await self._agent(key)
        await asyncio.gather(*[playit.delete_tunnel(key, tunnel["id"]) for tunnel in agent["tunnels"]], return_exceptions=True)
        agent_left = agent["problem"] != NOT_ACCEPTED  # without a good key the agent is gone already
        api_key = await self.cubby.read(API_KEY, "")
        if agent.get("id") and api_key:
            try:
                await playit.delete_agent(api_key, agent["id"])
                agent_left = False
            except Exception as error:
                print(f"[playit] the agent was not deleted: {getattr(error, 'code', error)}", flush=True)
        async with self.cubby.lock:
            servers = await self.cubby.servers_to_change()
            for config in servers.values():
                if config.get("playit_secret") == key:
                    self._take_away(config)
            await self.cubby.state.put("mc_servers", servers)
            await self._change_connections({}, remove=connection_id)
        return {"agent_left": agent_left}

    # ---- which server uses a connection now

    async def _users(self, servers: dict, recent: bool = True) -> dict[str, str]:
        """{key: the id of the server that is on with it}"""
        runs = await asyncio.gather(*[self.cubby.runs.find(server_id, recent=recent) for server_id in servers])
        started_with = {server_id: run.get("cfg") or {} for server_id, run in zip(servers, runs) if run}
        return {config["playit_secret"]: server_id for server_id, config in started_with.items()
                if config.get("address") == "playit" and config.get("playit_secret")}

    async def server_that_uses(self, key: str, besides: str = "") -> str:
        """The name of the server that is on with this key, or ""."""
        servers = {server_id: config for server_id, config in (await self.cubby.servers()).items() if server_id != besides}
        user = (await self._users(servers, recent=False)).get(key)
        return servers[user]["name"] if user and await self.cubby.runs.find_working(user) else ""

    async def must_be_free(self, server_id: str, config: dict) -> None:
        """Two servers that are on with the same connection take each other's players."""
        if config.get("address") != "playit" or not config.get("playit_secret"):
            return
        if name := await self.server_that_uses(config["playit_secret"], besides=server_id):
            raise ApiError(f"{name} is on with the same playit connection. Stop it, or pick an address of another "
                           "connection on the playit page.", 409)

    async def open_ports(self, server_id: str, config: dict) -> None:
        """All addresses of a connection come out at the server that is on. So the ones of other servers go to a closed
        port, or your friends join the wrong server."""
        key = config.get("playit_secret")
        if config.get("address") != "playit" or not key:
            return
        for _ in range(3):
            try:
                agent = await playit.read_agent(key)
                wrong = []
                for tunnel in agent["tunnels"]:
                    port = playit.port_of(tunnel["type"]) if uses(config, key, tunnel) else playit.CLOSED_PORT
                    if tunnel["type"] in TYPES and tunnel["id"] and tunnel["port"] not in (None, port):
                        wrong.append(playit.set_port(key, agent["id"], tunnel["id"], port))
                await asyncio.gather(*wrong)
                return
            except Exception as error:
                print(f"[mc] playit ports of {server_id} not set: {error!r}", flush=True)
                await asyncio.sleep(2)

    async def _open_ports_if_on(self, key: str) -> None:
        servers = await self.cubby.servers()
        if user := (await self._users(servers, recent=False)).get(key):
            await self.open_ports(user, servers[user])

    # ---- connecting: you approve Cubby on playit.gg ("claim"), and we get a key

    async def connect(self) -> dict:
        code = playit.new_code()
        await self.cubby.state.put(CLAIM, {"code": code, "at": time.time()})
        self.cubby.in_background(self._keep_claim_alive(code))
        return await self.check_claim()

    async def cancel(self) -> dict:
        await self.cubby.state.pop(CLAIM)
        return {"step": "off"}

    async def check_claim(self) -> dict:
        """Did you approve it? "step": off, waiting or connected."""
        claim = await self.cubby.read(CLAIM)
        if not claim:
            return {"step": "off"}
        code, problem = claim["code"], ""
        try:
            step = await playit.claim_step(code)
            if step == "UserAccepted":
                key = await playit.claim_key(code)
                await self._change_connections({id_of(key): {"key": key, "at": time.time()}})
                await self.cubby.state.pop(CLAIM)
                await self._say_hello(id_of(key))  # so the first address is there sooner
                return {"step": "connected", "id": id_of(key)}
            if step == "UserRejected":
                problem = "You did not approve it on playit.gg."
        except playit.PlayitError as error:
            if error.code in ("CodeExpired", "CodeNotFound", "InvalidCode"):
                problem = "The link is too old. Connect again."
        if not problem:
            return {"step": "waiting", "url": playit.claim_url(code), "code": code}
        await self.cubby.state.pop(CLAIM)
        return {"step": "off", "problem": problem}

    async def _keep_claim_alive(self, code: str) -> None:
        """playit.gg shows "waiting for agent" until someone asks about the claim, again and again. The page does that
        too, but a phone stops a page in the background, exactly while you are on playit.gg."""
        end = time.time() + CLAIM_SECONDS
        while time.time() < end:
            await asyncio.sleep(2)
            claim = await self.cubby.read(CLAIM)
            if not claim or claim.get("code") != code:
                return
            try:
                if await playit.claim_step(code) in ("UserAccepted", "UserRejected"):
                    return  # the next check_claim() of the page takes the key
            except playit.PlayitError:
                return
            except Exception:
                pass  # network: ask again

    # ---- making and deleting addresses

    async def add_address(self, connection_id: str, type_: str, name: str = "") -> dict:
        """The page asks this again while it is "pending". "made": it is there, with its id."""
        if type_ not in TYPES:
            raise ApiError("Unknown kind of address")
        key = await self._key(connection_id)
        lock = f"mc_playit_lock:{connection_id}"  # one maker at a time: the dashboard can run on several machines
        if not await self.cubby.state.put(lock, time.time(), skip_if_exists=True):
            if time.time() - float(await self.cubby.read(lock, 0) or 0) > LOCK_SECONDS:
                await self.cubby.state.pop(lock)  # left behind by a machine that stopped
            return PENDING
        try:
            tunnel_id = await playit.create_tunnel(key, name or "Cubby", type_)
        except playit.PlayitError as error:
            if error.code == "AgentVersionTooOld" and await self._say_hello(connection_id):
                return PENDING
            problem = playit.CREATE_ERRORS.get(error.code) or f"The address could not be made ({error.code})."
            return {"step": "problem", "problem": problem}
        finally:
            await self.cubby.state.pop(lock)
        await self.cubby.state.pop(f"mc_playit_hello:{connection_id}")  # the short run can stop
        self.cubby.in_background(self._open_ports_if_on(key))
        return {"step": "made", "id": tunnel_id}

    async def _say_hello(self, connection_id: str) -> bool:
        """playit.gg makes no address for a program that never ran. So run it shortly, without Minecraft.
        False: that took too long."""
        hello = f"mc_playit_hello:{connection_id}"
        since = float(await self.cubby.read(hello, 0) or 0)
        if not since:
            since = time.time()
            await self.cubby.state.put(hello, since)
            await self.cubby.modal.world_tool.spawn.aio("playit", connection_id, "playit")
        if time.time() - since < playit.HELLO_S + 20:
            return True
        await self.cubby.state.pop(hello)
        return False

    async def delete_address(self, connection_id: str, tunnel_id: str) -> None:
        key = await self._key(connection_id)
        tunnel = await self._tunnel(key, tunnel_id)
        if user := user_of(await self.cubby.servers(), key, tunnel):
            await self._must_be_off(user)
        try:
            await playit.delete_tunnel(key, tunnel_id)
        except playit.PlayitError as error:
            raise ApiError(f"playit.gg answered: {error.code}", 502) from error
        await self._give(key, tunnel, "")

    async def _tunnel(self, key: str, tunnel_id: str) -> dict:
        try:
            agent = await playit.read_agent(key)
        except playit.PlayitError as error:
            raise ApiError(NOT_ACCEPTED if error.bad_key else f"playit.gg answered: {error.code}", 502) from error
        tunnel = next((tunnel for tunnel in agent["tunnels"] if tunnel["id"] == tunnel_id), None)
        if not tunnel:
            raise ApiError("This address is gone. Reload the page.", 404)
        return tunnel

    async def _must_be_off(self, server_id: str) -> None:
        if await self.cubby.runs.find_working(server_id):
            raise ApiError(f"Stop {(await self.cubby.server(server_id))['name']} first.", 409)

    # ---- which server has which address

    async def assign(self, connection_id: str, tunnel_id: str, server_id: str) -> None:
        """Gives an address to a server, or to nobody (""). The address that the server had is free then."""
        key = await self._key(connection_id)
        tunnel = await self._tunnel(key, tunnel_id)
        servers = await self.cubby.servers()
        before = user_of(servers, key, tunnel)
        if before == server_id:
            return
        if before:
            await self._must_be_off(before)
        if server_id:
            config = await self.cubby.server(server_id)
            if not self._fits(config, key, tunnel):
                raise ApiError("This server can't use this address.")
            if await self.cubby.runs.find_alive(server_id):
                await self.must_be_free(server_id, {"address": "playit", "playit_secret": key})
        await self._give(key, tunnel, server_id)
        if server_id:
            self.cubby.in_background(self._tell_running_server(server_id))

    async def _give(self, key: str, tunnel: dict, server_id: str, only_if_free: bool = False) -> bool:
        async with self.cubby.lock:
            servers = await self.cubby.servers_to_change()
            if only_if_free and user_of(servers, key, tunnel) or server_id and server_id not in servers:
                return False
            for id_, config in servers.items():
                if id_ == server_id or config.get("playit_secret") != key:
                    continue
                if is_main(config, tunnel):  # also a server that uses Modal now, or it takes the address back later
                    self._take_away(config)
                elif config.get("playit_bedrock_tunnel") == tunnel["id"]:
                    self._take_away_bedrock(config)
            if server_id:
                self._write(servers[server_id], key, tunnel)
            await self.cubby.state.put("mc_servers", servers)
            return True

    @staticmethod
    def _write(config: dict, key: str, tunnel: dict) -> None:
        if config.get("playit_secret") != key:
            forget_playit(config)  # also its Bedrock address, that is of the other connection
        config.update(playit_secret=key, address="playit")
        is_bedrock = tunnel["type"] == playit.BEDROCK
        if is_bedrock:
            config["playit_bedrock_address"] = tunnel["address"]
        if is_bedrock and kind_of(config) != "bedrock":
            config.update(bedrock=True, playit_bedrock_tunnel=tunnel["id"], playit_bedrock_problem="")
            return
        address = bedrock.host_of(tunnel["address"]) if is_bedrock else tunnel["address"]
        config.update(playit_tunnel=tunnel["id"], playit_address=address, playit_problem="")

    @staticmethod
    def _take_away(config: dict) -> None:
        forget_playit(config)
        if config.get("address") == "playit":
            config["address"] = "modal"

    @staticmethod
    def _take_away_bedrock(config: dict) -> None:
        config["bedrock"] = False
        for name in ("playit_bedrock_tunnel", "playit_bedrock_address", "playit_bedrock_problem"):
            config.pop(name, None)

    # ---- a server that wants an address: in "New", and in its settings

    async def check_server(self, server_id: str, config: dict, try_again: bool = False) -> dict:
        """Goes one step further, and tells which step it is. The page asks again until it is "ready"."""
        if await self.cubby.read(CLAIM):
            answer = await self.check_claim()
            if answer["step"] != "connected":
                return answer
        connections = await self.connections()
        if not connections:
            return {"step": "off"}
        agents = dict(zip(connections, await asyncio.gather(*[self._agent(key) for key in connections.values()])))

        main = await self._find_or_make(server_id, playit.tunnel_type(kind_of(config)), connections, agents, try_again)
        if main["step"] != "ready":
            return main
        config = await self.cubby.server(server_id)
        main["problem"] = await self._tell_running_server(server_id) or main["problem"]
        if kind_of(config) == "bedrock":
            return main
        if not uses_bedrock(config):
            return {**main, "bedrock_step": "off"}
        # Its second address, of the same connection.
        id_ = id_of(config["playit_secret"])
        second = await self._find_or_make(server_id, playit.BEDROCK, {id_: connections[id_]}, agents, try_again)
        return {**main, "bedrock_step": second["step"], "bedrock_problem": second["problem"],
                "bedrock_address": second.get("address", "")}

    async def _find_or_make(self, server_id: str, type_: str, connections: dict, agents: dict, try_again: bool) -> dict:
        """The address that this server has. Else one that is free, and else a new one."""
        servers = await self.cubby.servers()
        config = await self.cubby.server(server_id)
        all_ = [(id_, tunnel) for id_ in connections for tunnel in agents[id_]["tunnels"] if tunnel["type"] == type_]
        wants = {**config, "address": "playit"}
        mine = next(((id_, tunnel) for id_, tunnel in all_ if uses(wants, connections[id_], tunnel)), None)
        if mine and user_of(servers, connections[mine[0]], mine[1]) not in ("", server_id):
            mine = None  # it went to another server, while this one used Modal
        if not mine:
            free = [(id_, tunnel) for id_, tunnel in all_ if not user_of(servers, connections[id_], tunnel)]
            # The connection that the fewest servers use: then most servers can be on together.
            quiet = sorted(connections, key=lambda id_: (
                bool(agents[id_]["problem"]),
                sum(user_of(servers, connections[id_], tunnel) != "" for tunnel in agents[id_]["tunnels"]),
            ))
            mine = min(free, key=lambda item: quiet.index(item[0]), default=None)
            if not mine:
                return await self._make_for(server_id, config, type_, quiet[0], agents[quiet[0]], try_again)
        id_, tunnel = mine
        if not tunnel["address"]:
            return PENDING
        now = {name: value for name, value in config.items() if name.startswith("playit") or name in ("address", "bedrock")}
        then = {**config}
        self._write(then, connections[id_], tunnel)
        if any(then.get(name) != now.get(name) for name in {*now, "playit_tunnel", "playit_bedrock_tunnel", "address"}):
            if not await self._give(connections[id_], tunnel, server_id, only_if_free=user_of(servers, connections[id_], tunnel) != server_id):
                return PENDING  # another server was quicker
        address = bedrock.host_of(tunnel["address"]) if kind_of(config) == "bedrock" else tunnel["address"]
        return {"step": "ready", "address": address, "problem": tunnel["problem"]}

    async def _make_for(self, server_id: str, config: dict, type_: str, connection_id: str, agent: dict, try_again: bool) -> dict:
        if agent["problem"]:
            return {"step": "bad_key" if agent["problem"] == NOT_ACCEPTED else "problem", "problem": agent["problem"]}
        saved_as = "playit_bedrock_problem" if type_ == playit.BEDROCK and kind_of(config) != "bedrock" else "playit_problem"
        if config.get(saved_as) and not try_again:
            return {"step": "problem", "problem": config[saved_as]}  # it failed before: only again when you ask
        answer = await self.add_address(connection_id, type_, config["name"])
        if answer.get("problem", "") != config.get(saved_as, ""):
            async with self.cubby.change_server(server_id) as changed:
                changed[saved_as] = answer.get("problem", "")
        return answer if answer["step"] == "problem" else PENDING

    async def _tell_running_server(self, server_id: str) -> str:
        """Gives a running server its new key, so it does not need a restart. Gives the problem, or ""."""
        config = (await self.cubby.servers()).get(server_id)
        run = await self.cubby.runs.find_alive(server_id)
        if not config or not run or not run.get("api_host") or config.get("address") != "playit":
            return ""
        started_with = run.get("cfg") or {}
        key = config["playit_secret"]
        if started_with.get("address") == "playit" and started_with.get("playit_secret") == key:
            if started_with.get("playit_tunnel") != config.get("playit_tunnel"):  # another address of the same connection
                await self.open_ports(server_id, config)
                await self.cubby.power.remember_settings(server_id, run, {"playit_tunnel": config.get("playit_tunnel")})
            return ""
        try:
            await self.must_be_free(server_id, config)
        except ApiError as error:
            return error.message
        await self.open_ports(server_id, config)
        try:
            body = {"secret": key, "address": config.get("playit_address") or ""}
            answer = await self.cubby.runs.call(run, "POST", "/api/playit", body)
        except Exception:
            return ""  # it works from the next start
        if answer.status_code == 200:
            settings = {name: config.get(name) for name in ("playit_secret", "playit_tunnel", "address")}
            await self.cubby.power.remember_settings(server_id, run, settings)
        return ""
