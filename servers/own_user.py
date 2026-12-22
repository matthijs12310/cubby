"""Each game server runs as a user of its own, that can only open the folder of that server.

Plugins and mods are programs from strangers. As root one of them could read the worlds of your other servers, and also
everything that Cubby keeps on Modal: the machine has a door to that, which is only open for root.

Our own supervisor starts as root, for the downloads. While the game runs it has only the rights of that user too
(`share_rights`), so a plugin can't trick it into opening the file of another server.
mc_host.supervisor_code() sends this file along. Standard library only.
"""

import os
import shutil
import signal
import threading
import zlib
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

HOME = Path("/tmp/cubby-home")
SECRET = ("MC_", "MCG_", "MODAL_", "PLAYIT_")  # these variables are not for the game


class OwnUser:
    def __init__(self, server_id: str, data: Path, server: Path):
        self.data, self.server = data, server
        self.number = 20000 + zlib.crc32(server_id.encode()) % 40000  # the same each time: the files belong to it
        self.is_on = os.geteuid() == 0  # not when you try it on your own computer
        self._lock = threading.Lock()
        self._shares, self._needs_root = False, 0

    # ---- the files

    def prepare(self) -> None:
        """Once on each machine, before anything of this server is opened."""
        if not self.is_on:
            return
        os.setgroups([])
        with open("/etc/passwd", "a") as users:
            users.write(f"cubby:x:{self.number}:{self.number}::{HOME}:/usr/sbin/nologin\n")
        HOME.mkdir(exist_ok=True)
        self.give(HOME)
        servers = self.server.parent
        others = [path for path in servers.iterdir() if path != self.server]
        others += [path for path in self.data.iterdir() if path != servers and path.name not in ("jars", "bin")]
        for path in others:
            if path.is_dir() and path.stat().st_mode & 0o077:
                path.chmod(0o700)
        self.give(self.server)
        self.server.chmod(0o700)

    def give(self, folder: Path) -> None:
        """All in this folder belongs to the user. Links to a place outside it go away."""
        if not self.is_on or not folder.exists():
            return
        inside = folder.resolve()

        def give(path: str) -> None:
            try:
                if os.path.islink(path) and not Path(path).resolve().is_relative_to(inside):
                    os.unlink(path)
                elif os.lstat(path).st_uid != self.number:
                    os.lchown(path, self.number, self.number)
            except FileNotFoundError:
                pass

        with ThreadPoolExecutor(16) as pool:  # the Volume takes a millisecond for each file
            for place, folders, files in os.walk(folder):
                list(pool.map(give, [os.path.join(place, name) for name in (*folders, *files)]))
        give(str(folder))

    # ---- programs

    def options(self) -> dict:
        """For subprocess.Popen."""
        env = {name: value for name, value in os.environ.items() if not name.startswith(SECRET)}
        if not self.is_on:
            return {"env": env}
        return {"env": {**env, "HOME": str(HOME), "USER": "cubby"}, "user": self.number, "group": self.number, "extra_groups": []}

    def end_all(self) -> None:
        """Ends what a plugin left running."""
        if not self.is_on:
            return
        for path in Path("/proc").glob("[0-9]*"):
            try:
                if path.stat().st_uid == self.number:
                    os.kill(int(path.name), signal.SIGKILL)
            except (OSError, ValueError):
                pass

    # ---- the rights of the supervisor itself

    def share_rights(self, shares: bool) -> None:
        """True while the game runs."""
        with self._lock:
            self._shares = shares
            self._set()

    @contextmanager
    def as_root(self):
        """For the few things that need it while the game runs. Nothing in the folder of the server."""
        with self._lock:
            self._needs_root += 1
            self._set()
        try:
            yield
        finally:
            with self._lock:
                self._needs_root -= 1
                self._set()

    def _set(self) -> None:
        if not self.is_on:
            return
        wanted = self.number if self._shares and not self._needs_root else 0
        if os.geteuid() != wanted:
            os.seteuid(0)
            os.setegid(wanted)
            os.seteuid(wanted)


def is_real(path: Path) -> bool:
    """A normal file, not a link to somewhere else."""
    return path.is_file() and not path.is_symlink()


def delete(folder: Path) -> None:
    """Also when it is a link: then only the link."""
    if folder.is_symlink():
        folder.unlink()
    shutil.rmtree(folder, ignore_errors=True)
