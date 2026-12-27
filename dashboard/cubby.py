"""What all parts of the dashboard share.

What is saved in the Modal Dict:

  mc_servers          the settings of all Minecraft servers: {server id: config}
  mc_run:<id>         the server is on: its token, call id, start time and the config it started with
  mc_net:<id>         the addresses of that machine (written by servers/mc_host.py)
  mc_room:<id>, mc_room_at:<id>   the restart at the end of the longest run, see end_of_run.py
  mc_plugins:<id>     which plugin file came from which Modrinth project
  mc_pic:<what>:<id>  pictures: "icon", "game" (the icon for Minecraft itself) and "bg" (friends page)
  version             the version of Cubby that is deployed (routes/update.py and setup.py)
  has_card            a credit card is linked to Modal, so there is more credit (routes/credits.py)
  mc_playit           the connections with playit.gg: {connection id: its key}, see playit_setup.py
  mc_playit_claim, mc_playit_hello:<id>, mc_playit_lock:<id>   making a connection and its addresses
  mc_backup:<id>, mc_backup_at:<id>                          a backup that is being made
  mc_latest:<kind>, mc_exp:<kind>, mc_fast:<version>         see versions.py and server_status.py
  railway, railway_login   your login with Railway and the project for join to start, see railway.py
  move_code, move_out, move_in, move_in_at   moving to another account, see servers/move.py
  update, update_call   installing a newer Cubby, see servers/self_update.py
  moved_here          when everything came to this account
  desktops            the settings of all desktops: {desktop id: settings}
  desktop_*:<id>, win, win_*                                 the desktops, see servers/desktops.py

What is on the Volume:

  /servers/<id>/      one folder per Minecraft server
  /jars/              the Minecraft programs
  /bin/               tools, like the playit program
"""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .desktop_settings import DesktopSettings
from .end_of_run import EndOfRun
from .errors import ApiError, NoAnswer
from .moving import Moving
from .pictures import Pictures
from .playit_setup import PlayitSetup
from .railway import Railway
from .server_power import ServerPower
from .server_runs import ServerRuns
from .server_settings import public_config, with_defaults
from .server_status import ServerStatus
from .state_cache import CachedDict
from .versions import Versions

# Everything that is saved about one server, next to its settings and its folder.
KEYS_OF_A_SERVER = (
    "mc_run", "mc_net", "mc_plugins",
    "mc_backup", "mc_backup_at", "mc_pic:icon", "mc_pic:game", "mc_pic:bg", "mc_room", "mc_room_at",
)


@dataclass
class ModalParts:
    """What dash_app.py makes on Modal and gives to the dashboard."""

    state: Any  # the Dict with all settings
    volume: Any  # the Volume with all files of the Minecraft servers
    region: str | None  # None: anywhere
    minecraft_image: Any
    run_minecraft: Any  # function: one running Minecraft server
    waiting_room: Any  # function: where players wait while their server restarts
    world_tool: Any  # function: backup, restore and import of a world
    prepare_fast_start: Any  # function: the files that make a Minecraft version start fast
    run_desktop: Any  # function: one session of a desktop
    send_files: Any  # web app: gives everything to a Cubby on another account
    receive_files: Any  # function: gets everything from the old Cubby
    update_cubby: Any  # function: installs the newest Cubby over this one
    dashboard: Any  # web app: the dashboard itself, for its address


class Cubby:
    def __init__(self, parts: ModalParts):
        self.modal = parts
        self.region = parts.region
        self.volume = parts.volume
        self.state = CachedDict(parts.state)
        self.lock = asyncio.Lock()  # one change at a time
        self._background_tasks: set = set()
        self._restoring: set = set()  # ids of servers that get the world of a backup now

        self.versions = Versions(self)
        self.runs = ServerRuns(self)
        self.status = ServerStatus(self)
        self.power = ServerPower(self)
        self.end_of_run = EndOfRun(self)
        self.pictures = Pictures(self)
        self.desktops = DesktopSettings(self)
        self.playit = PlayitSetup(self)
        self.railway = Railway(self)
        self.moving = Moving(self)

    # ---- saved settings

    async def read(self, key: str, default=None):
        """The value of now. An error when the Dict does not answer: nobody may think then that a server is off."""
        for attempt in range(1, 4):
            try:
                return await self.state.get(key, default)
            except Exception as error:
                if attempt == 3:
                    raise NoAnswer() from error
                await asyncio.sleep(0.3 * attempt)

    async def read_recent(self, key: str, default=None):
        """At most a minute old. Fast, and only to show something. The page keeps what it has when this gives an error."""
        try:
            return await self.state.get_recent(key, default)
        except Exception as error:
            raise NoAnswer() from error

    async def read_or(self, key: str, default):
        """Like read_recent(), but `default` when the Dict does not answer. For things that do not matter much."""
        try:
            return await self.read_recent(key, default)
        except NoAnswer:
            return default

    async def clear_keys(self, server_id: str, *names: str) -> None:
        await asyncio.gather(*[self.state.pop(f"{name}:{server_id}") for name in names], return_exceptions=True)

    # ---- the Minecraft servers

    async def servers(self, recent: bool = False) -> dict[str, dict]:
        """{server id: config} of all servers."""
        read = self.read_recent if recent else self.read
        saved = await read("mc_servers", {})
        return {server_id: with_defaults(config) for server_id, config in saved.items()} if isinstance(saved, dict) else {}

    async def server(self, server_id: str, recent: bool = False) -> dict:
        """The config of one server."""
        config = (await self.servers(recent)).get(server_id)
        if not config:
            raise ApiError("Server not found", 404)
        return config

    async def servers_to_change(self) -> dict[str, dict]:
        """Hold `lock` until you saved them."""
        return await self.servers()

    @asynccontextmanager
    async def change_server(self, server_id: str):
        """Change the config inside `async with`, and it is saved after it. An error inside saves nothing."""
        async with self.lock:
            servers = await self.servers_to_change()
            if server_id not in servers:
                raise ApiError("Server not found", 404)
            yield servers[server_id]
            await self.state.put("mc_servers", servers)

    @asynccontextmanager
    async def restoring(self, server_id: str):
        """Inside `async with` the server can not start, and nothing else may change its files."""
        async with self.lock:
            self.must_not_restore(server_id)
            if await self.runs.find_working(server_id):
                raise ApiError("Stop the server first.", 409)
            self._restoring.add(server_id)
        try:
            yield
        finally:
            self._restoring.discard(server_id)

    def must_not_restore(self, server_id: str) -> None:
        if server_id in self._restoring:
            raise ApiError("A backup is being restored. Wait a moment.", 409)

    def server_for_page(self, server_id: str, config: dict) -> dict:
        return {"id": server_id, **public_config(config, self.region)}

    # ---- files on the Volume

    async def list_folder(self, path: str) -> list:
        """Empty when the folder does not exist."""
        try:
            return await self.volume.listdir.aio(path)
        except Exception:
            return []

    async def file_names(self, folder: str) -> set[str]:
        return {Path(entry.path).name for entry in await self.list_folder(folder)}

    async def read_file(self, path: str) -> bytes:
        return b"".join([chunk async for chunk in self.volume.read_file.aio(path)])

    # ---- work that goes on after the answer

    def in_background(self, work) -> asyncio.Task:
        """Python can stop a task that nobody holds on to, so this holds on to it."""
        task = asyncio.create_task(work)
        self._background_tasks.add(task)
        task.add_done_callback(self._background_tasks.discard)
        return task
