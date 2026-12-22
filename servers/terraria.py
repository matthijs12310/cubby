"""Terraria: the normal server ("terraria"), TShock ("tshock") for plugins and permissions, and tModLoader ("tmodloader") for mods.

They run in the same supervisor as Minecraft (mc_supervisor.py), which uses this file for everything that is different:
the download, the settings, and the lines in the log. mc_host.supervisor_code() sends it along. Standard library only.
"""

import json
import os
import re
import shutil
import tarfile
import urllib.request
import zipfile
from pathlib import Path

import software

PORT = 25565  # the port that Modal and playit.gg forward to, the same as for Minecraft
PROGRAM = Path("/tmp/terraria")  # unpacked on the machine itself
DOTNET = "https://builds.dotnet.microsoft.com/dotnet/Runtime"  # The normal server brings its own
DOTNET_VERSION = {"tshock": "9.0", "tmodloader": "8.0"}
PROGRAMS = {"terraria": "TerrariaServer.bin.x86_64", "tshock": "TShock.Server", "tmodloader": "tModLoader.dll"}
SIZES = {"small": 1, "medium": 2, "large": 3}
MODES = {"classic": 0, "expert": 1, "master": 2, "journey": 3}
ENVIRONMENT = {
    "DOTNET_ROOT": str(PROGRAM / "dotnet"),
    # Without the language files that our small machine does not have.
    "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT": "1",
    "DOTNET_SYSTEM_GLOBALIZATION_PREDEFINED_CULTURES_ONLY": "0",
    "DOTNET_gcConcurrent": "0",
}


def environment(kind: str, server: Path) -> dict:
    """.NET cleans its memory each time it filled this much. On Modal it picks far too little by itself, and a start took
    45 seconds in place of 8. A new world goes twice as fast with even more, but that is too much for a small server
    to keep, so only the start that makes the world gets it."""
    if kind not in DOTNET_VERSION:
        return {}
    megabytes = 64 if (server / "world" / "world.wld").exists() else 256
    return {**ENVIRONMENT, "DOTNET_GCgen0size": hex(megabytes * 1024 * 1024)}


def prepare(kind: str, package: Path, saved: Path, download) -> Path:
    """Unpacks the server, and gives its program. `saved` is a folder on the Volume for .NET."""
    folder = PROGRAM / package.stem
    if not folder.exists():  # there already after a restart on this machine
        unfinished = folder.with_name("unfinished")
        shutil.rmtree(unfinished, ignore_errors=True)
        with zipfile.ZipFile(package) as z:
            z.extractall(unfinished)
        for inside in unfinished.glob("*.tar"):
            with tarfile.open(inside) as tar:
                tar.extractall(unfinished, filter="data")
            inside.unlink()
        unfinished.rename(folder)
    if kind in DOTNET_VERSION:
        _add_dotnet(DOTNET_VERSION[kind], saved, download)
    program = next(folder.rglob(PROGRAMS[kind]), None)
    if not program:
        raise RuntimeError(f"The download of {software.KINDS[kind]['name']} is not as expected.")
    program.chmod(0o755)
    return program


def _add_dotnet(wanted: str, saved: Path, download) -> None:
    if (PROGRAM / "dotnet").exists():
        return
    known = sorted(saved.glob(f"dotnet-{wanted}.*.tar.gz"), key=lambda path: software.vtuple(path.name))
    try:
        with urllib.request.urlopen(f"{DOTNET}/{wanted}/latest.version", timeout=20) as answer:
            version = answer.read().decode().split()[-1]
        package = saved / f"dotnet-{version}.tar.gz"
        if not package.exists():
            download(f"{DOTNET}/{version}/dotnet-runtime-{version}-linux-x64.tar.gz", package)
    except Exception:
        if not known:
            raise
        package = known[-1]
    with tarfile.open(package) as tar:
        tar.extractall(PROGRAM / "dotnet", filter="data")


def command(kind: str, program: Path, server: Path) -> list[str]:
    if kind == "tmodloader":  # it only finds its own files when it starts in its own folder
        return ["env", "-C", str(program.parent), str(PROGRAM / "dotnet" / "dotnet"), str(program), "-server", "-nosteam",
                "-config", str(server / "serverconfig.txt"), "-modpath", str(server / "mods"), "-tmlsavedirectory", str(server / "tModLoader")]
    start = [str(program), "-config", str(server / "serverconfig.txt")]
    if kind == "tshock":
        (server / "plugins").mkdir(exist_ok=True)
        start += ["-configpath", str(server / "tshock"), "-logpath", str(server / "tshock" / "logs"),
                  "-worldselectpath", str(server / "world"), "-additionalplugins", str(server / "plugins")]
    return start


def write_settings(kind: str, server: Path, props: dict, name: str) -> None:
    """serverconfig.txt. What you add there yourself stays."""
    players = max(1, min(255, int(props.get("max-players") or 8)))
    ours = {
        "world": server / "world" / "world.wld",
        "autocreate": SIZES.get(props.get("world-size"), 2),  # these four are only for a new world
        "worldname": name,
        "difficulty": MODES.get(props.get("world-mode"), 0),
        "seed": props.get("level-seed") or "",
        "maxplayers": players,
        "port": PORT,
        "password": props.get("password") or "",
        "motd": props.get("motd") or "",
        "banlist": server / "banlist.txt",
        "upnp": 0,
    }
    path = server / "serverconfig.txt"
    old = path.read_text(encoding="utf-8", errors="replace").splitlines() if path.exists() else ["secure=1"]
    kept = [line for line in old if line.split("=", 1)[0].strip().lower() not in ours]
    path.write_text("\n".join([*kept, *(f"{key}={value}" for key, value in ours.items())]) + "\n", encoding="utf-8")
    (server / "world").mkdir(exist_ok=True)
    if kind == "tshock":  # it takes these from a file of its own
        _change_json(server / "tshock" / "config.json", {
            "ServerPassword": ours["password"], "ServerPort": PORT, "MaxSlots": players})


def _change_json(path: Path, values: dict) -> None:
    config = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    config.setdefault("Settings", {}).update(values)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(config, indent=2, ensure_ascii=False), encoding="utf-8")


# ---- the log

# "3.4% - Generating world terrain - 61.0%", and "Settling liquids 40%". There are thousands of these.
PERCENT_RE = re.compile(r"^(?:(\d+(?:\.\d+)?)% - )?.*?\d+(?:\.\d+)?%$")
WORLD_STEPS = 110  # about so many lines come while a new world is made
READY = "Server started"
NOT_LOADED_RE = re.compile(r"^An error occurred while loading (.+)$")  # tModLoader goes on without that mod
# A chat message starts with "<name>", so nobody can write these lines in the chat.
JOIN_RE = re.compile(r"^([^<>]{1,20}) has joined\.(?: IP: .*)?$")
LEFT_RE = re.compile(r"^([^<>]{1,20}) has left\.$")
# The answer to "playing". The normal server: a line for each player, and then how many. TShock: the other way around.
PLAYER_RE = re.compile(r"^(.{1,20}) \(\S+:\d+\)$")
COUNT_RE = re.compile(r"^(?:No|\d+) players? connected\.$")
TSHOCK_COUNT_RE = re.compile(r"^Online Players \((\d+)/\d+\)$")
TSHOCK_NOBODY = "There are currently no players online."


def clean(line: str) -> str:
    """Without the ": " where you would type."""
    return re.sub(r"^(?:: ?)+", "", line.replace("\ufeff", "").rstrip())


class PlayerList:
    """Reads the answer to "playing", which Cubby asks now and then. Nobody has to see that in the console."""

    def __init__(self):
        self._names: list[str] = []
        self._left = None  # TShock: how many names still come
        self._is_asked = False

    def ask(self) -> str:
        self._names, self._left, self._is_asked = [], None, True
        return "playing"

    def read(self, line: str) -> tuple[bool, list[str] | None]:
        """(the line belongs to the answer, the names when the answer is complete)"""
        if not self._is_asked:
            return False, None
        if line == "Server executed: /playing.":
            return True, None
        if self._left is not None:
            names = line.split(", ")
            self._names += names
            self._left -= len(names)
            return (True, self._done()) if self._left <= 0 else (True, None)
        if m := TSHOCK_COUNT_RE.match(line):
            self._left = int(m[1])
            return True, None
        if line == TSHOCK_NOBODY or COUNT_RE.match(line):
            return True, self._done()
        if m := PLAYER_RE.match(line):
            self._names.append(m[1])
            return True, None
        return False, None

    def _done(self) -> list[str]:
        self._is_asked = False
        return self._names


# ---- players

NAME_RE = re.compile(r"[^\x00-\x1f\"\\/<>]{1,20}")


def banned(server: Path) -> list[str]:
    """banlist.txt of the normal server has two lines for each player: "//name" and the address."""
    try:
        lines = (server / "banlist.txt").read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    return list(dict.fromkeys(line[2:].strip() for line in lines if line.startswith("//")))


def unban(server: Path, name: str) -> None:
    """There is no command for it, but the server reads the file again for everyone who joins."""
    path = server / "banlist.txt"
    lines, kept, is_his = path.read_text(encoding="utf-8", errors="replace").splitlines(), [], False
    for line in lines:
        if line.startswith("//"):
            is_his = line[2:].strip() == name
        if not is_his:
            kept.append(line)
    unfinished = path.with_suffix(".tmp")
    unfinished.write_text("".join(f"{line}\n" for line in kept), encoding="utf-8")
    os.replace(unfinished, path)


def player_command(kind: str, action: str, name: str) -> str | None:
    """None: this kind can't do it. TShock has bans with a reason and an end, so those stay in its own commands."""
    if kind == "tshock":
        return f'kick "{name}"' if action == "kick" else None
    return f"{action} {name}" if action in ("kick", "ban") else None
