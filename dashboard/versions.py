"""Which Minecraft versions there are. The lists come from the makers of each kind (servers/software.py)."""

import asyncio
import re
import time

from servers import plugins, software

from .server_settings import kind_of

LIST_SECONDS = 600
EXPERIMENTAL_SECONDS = 6 * 3600


class Versions:
    def __init__(self, cubby):
        self.cubby = cubby
        self._lists: dict = {}  # kind -> (when, versions)
        self._looking: dict = {}  # what we look up in the background -> its task

    async def all(self, kind: str) -> list[str]:
        """Newest first."""
        when, versions = self._lists.get(kind, (0.0, []))
        if time.time() - when > LIST_SECONDS:
            try:
                versions = await asyncio.to_thread(software.versions, kind)
                self._lists[kind] = (time.time(), versions)
            except Exception:
                if not versions:  # an old list is better than none
                    raise
        return versions

    async def latest(self, kind: str) -> str:
        """What "Latest" is now. The page never waits for it: a new look happens in the background."""
        known = plugins.latest_known(kind)
        if not known["fresh"]:
            async def look():
                await self.cubby.state.put(f"mc_latest:{kind}", await plugins.latest(kind))

            self._look_up(f"latest {kind}", look)
        return known["version"] or str(await self.cubby.read_recent(f"mc_latest:{kind}", "") or "")

    async def experimental(self, kind: str, versions: list[str]) -> list[str] | None:
        """The versions without a stable build. None: not known yet, the page asks again."""
        saved = await self.cubby.read_recent(f"mc_exp:{kind}") or {}
        known = {*saved.get("exp", []), *saved.get("stable", [])}
        is_old = time.time() - saved.get("at", 0) > EXPERIMENTAL_SECONDS
        if is_old or not known.issuperset(versions):
            async def look():
                found = await asyncio.to_thread(software.experimental, kind, saved.get("stable", []))
                await self.cubby.state.put(f"mc_exp:{kind}", {**found, "at": time.time()})

            self._look_up(f"experimental {kind}", look)
        return saved.get("exp")

    def _look_up(self, name: str, look) -> None:
        """Runs `look` in the background, once at a time."""
        if name in self._looking:
            return

        async def try_it():
            try:
                await look()
            except Exception:
                pass  # the download site is not answering: the next time tries again
            finally:
                self._looking.pop(name, None)

        self._looking[name] = asyncio.create_task(try_it())

    async def of_world(self, server_id: str) -> str:
        """The version that opened this world last. "": it never started."""
        try:
            version = (await self.cubby.read_file(f"/servers/{server_id}/.mcg_version")).decode().strip()
        except Exception:
            return ""
        return version if re.fullmatch(r"[0-9.]+", version) else ""

    async def of_next_start(self, server_id: str, config: dict) -> str:
        """The version this server will start with. "Latest" never goes back to an older version."""
        if config["version"] != "latest":
            return config["version"]
        latest, last = await asyncio.gather(plugins.latest(kind_of(config)), self.of_world(server_id))
        return last if last and software.vtuple(last) > software.vtuple(latest) else latest

    async def to_show(self, status: dict, config: dict) -> str:
        """A number, also when the setting is "latest"."""
        version = status.get("version") or config["version"]
        if version == "latest":
            return await self.latest(kind_of(config)) or version
        return version
