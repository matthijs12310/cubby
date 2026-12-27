"""Supervisor of a Minecraft or Terraria server. Runs inside the Modal Function or Sandbox of one server.

- Downloads the server (MC_KIND: Paper, Fabric, ...) for MC_VERSION, cached on the Volume, and picks a matching Java.
- Runs the server, keeps the console log, accepts console commands.
- Small HTTP API on :8080 (Bearer MC_TOKEN) for the dashboard: state, log, command, stop, backup.
- Stops itself after MC_IDLE_MIN minutes with no players, then commits the Volume.
- SIGUSR1 = Modal interrupts this machine: warns players, saves and stops within ~20 s.
- Optional playit.gg agent (PLAYIT_SECRET) for a fixed join address.
- MC_BEDROCK: the playit.gg address for Bedrock players (bedrock.py).
- MC_JOINS: which other versions of Minecraft can join (via.py).
- MC_ADDRESS=minekube: a fixed address without an account, with the Minekube Connect plugin or its proxy (minekube_gate.py).

- Started with MC_MAKE=1 it runs no server, but makes the "fast start" files of one version (see fast_command).

Standard library only.
"""

import base64
import functools
import hashlib
import json
import math
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
import zlib
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import bedrock
import extras
import minekube_gate
import pumpkin
import quiet
import software
import own_user
import run_log
import terraria
import tmodloader
import via

DATA = Path(os.environ.get("MC_DATA", "/data"))
SID = os.environ["MC_ID"]
SRV = DATA / "servers" / SID
JARS = DATA / "jars"
FAST = JARS / "fast"  # one .pack for each server file and Java version
BIN = DATA / "bin"
TOKEN = os.environ["MC_TOKEN"]
KIND = os.environ.get("MC_KIND", "paper")
VERSION = os.environ.get("MC_VERSION", "latest")
IS_PUMPKIN = KIND == "pumpkin"
IS_TERRARIA = KIND in software.TERRARIA_KINDS
IS_BEDROCK = KIND == "bedrock"  # Microsoft's own server
IS_JAVA = not IS_TERRARIA and not IS_BEDROCK  # knows the commands of Minecraft Java
GAME = software.game_of(KIND)
STOP, SAVE = ("exit", "save") if IS_TERRARIA else ("stop", "save-all flush")  # commands of the server
RAM_MB = int(os.environ.get("MC_RAM_MB", "2048"))
IDLE_MIN = float(os.environ.get("MC_IDLE_MIN", "10"))
BACKUP_HOURS = float(os.environ.get("MC_BACKUP_HOURS", "0") or 0)  # 0: only the backups that you make yourself
PROPS = json.loads(os.environ.get("MC_PROPS", "{}") or "{}")
ICON = os.environ.get("MC_ICON", "")
ICON_IS_OWN = bool(os.environ.get("MC_ICON_IS_OWN"))  # your own picture, not a drawn icon
ALLOW = [n for n in os.environ.get("MC_ALLOW", "").split(",") if n]  # goes on the whitelist at the first start
PLAYIT_SECRET = os.environ.get("PLAYIT_SECRET", "").strip()
DEADLINE = float(os.environ.get("MC_DEADLINE", "0") or 0)  # end of "max run time" (epoch), 0 = none
LATEST = float(os.environ.get("MC_LATEST", "0") or 0)  # how far more_time() can move that. Modal ends the machine soon after it
HOME = os.environ.get("MC_HOME", "")  # the address of the dashboard
ADDRESS = os.environ.get("MC_ADDRESS", "modal")
BEDROCK = os.environ.get("MC_BEDROCK", "")  # where Bedrock players join
JOINS = json.loads(os.environ.get("MC_JOINS", "") or "{}")  # which other versions of Minecraft can join
MODS = [mod for mod in os.environ.get("MC_MODS", "").split(",") if mod]  # only for tModLoader
WAS = os.environ.get("MC_WAS", "")  # the kind it was, when it was changed in the settings
RESUMED = os.environ.get("MC_RESUMED", "")  # "saved"/"unsaved" when Modal started this server again
BOOT_ID = f"{time.time():.0f}-{os.getpid()}"
CONNECT_REPO = "https://github.com/minekube/connect-java/releases"
UA = software.UA
JAVA_DIRS = {25: "/opt/java/25", 21: "/opt/java/21", 17: "/opt/java/17", 11: "/opt/java/11", 8: "/opt/java/8"}
WORLD_DIRS = ("world", "world_nether", "world_the_end")

user = own_user.OwnUser(SID, DATA, SRV)
lock = threading.Lock()
log_news = threading.Condition(lock)  # a new line in the log
log_lines: list[tuple[int, str]] = []
log_seq = 0
saved_log = run_log.RunLog(DATA / "logs" / SID)
state = {
    "boot": BOOT_ID,
    "status": "preparing",  # preparing, starting, running, stopping, stopped, error
    "step": "Preparing",
    "version": VERSION,
    "build": None,
    "players": [],
    "max_players": None,
    "started_at": time.time(),
    "ready_at": None,
    "last_player_at": time.time(),
    "idle_min": IDLE_MIN,
    "deadline": DEADLINE,  # the end of the max run time
    "latest": LATEST,
    "error": None,
    "progress": 0.2,  # 0-1, how far the start or the stop is
    "backup": None,  # percent while a backup is made
    "backup_error": None,
    "stop_at": None,  # when Stop was pressed, and after how many seconds the server is ended by force
    "stop_limit": None,
    "killed": False,
    "address_problem": None,
    "fast_need": None,  # the dashboard makes the fast start files for this one: {"kind", "version", "key"}
    "restarts": bool(HOME),  # it can start again after the longest run. Older ones can not
    "minekube": "",  # the Minekube name that is loaded now
    "takes_minekube_key": True,  # restart() does. Older ones did not
    "bedrock": "",  # the address for Bedrock players that is loaded now
    "extras": [],  # the plugins and mods that Cubby added to this start, see extras.py
    "playit_step": "",  # "start" or "test", while playit is being connected to a running server
    "cpu_used": None,  # cores
    "mem_used": None,  # MB that Java really uses (it takes all of its memory at the start)
}
proc: subprocess.Popen | None = None
stop_requested = threading.Event()
ready = threading.Event()  # Minecraft finished loading
own_list = threading.Event()  # the next answer to "list" is for Cubby itself
restarting = threading.Event()  # only Minecraft, with new settings
server_file = ""  # the name of the program in JARS
LONGEST_START_S = 45 * 60
interrupted = threading.Event()  # by Modal: every second counts


ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def log(line: str) -> None:
    global log_seq
    line = ANSI_RE.sub("", line).rstrip("\r\n")
    with lock:
        log_seq += 1
        log_lines.append((log_seq, line))
        saved_log.add(line)
        if len(log_lines) > 3000:
            del log_lines[:500]
        log_news.notify_all()
    print(line, flush=True)


def set_state(**kw) -> None:
    with lock:
        state.update(kw)


def http_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def download(url: str, dest: Path, on_part=None) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    agent = f"Mozilla/5.0 {UA}" if "minecraft.net/" in url else UA  # that site only answers browsers
    req = urllib.request.Request(url, headers={"User-Agent": agent})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        while part := r.read(1 << 20):
            f.write(part)
            if on_part and total:
                on_part(f.tell() / total)
    tmp.replace(dest)


def is_old(path: Path) -> bool:
    return time.time() - path.stat().st_mtime > 30 * 86400


def delete_old_programs(command: list[str]) -> None:
    """Every build of a server or plugin stays on the Volume. Those that no server started with for a month go away."""
    used = " ".join([server_file, *command])
    try:
        for file in JARS.iterdir():
            if file.name in used:
                file.touch()
            elif file.name.endswith((".jar", ".zip", ".part")) and is_old(file):
                file.unlink()
    except OSError as e:
        log(f"[manager] {e}")


def last_version() -> str | None:
    f = SRV / ".mcg_version"
    return f.read_text().strip() or None if f.exists() else None


def pick_version() -> str:
    """Never moves an existing world to an older version (Minecraft can't open it)."""
    last = last_version()
    if VERSION in ("", "latest"):
        return software.latest(KIND, last or "")
    if last and software.vtuple(VERSION) < software.vtuple(last):
        raise RuntimeError(f"This world was last opened with {GAME} {last}. "
                           f"Pick {last} or newer (an older version can't open it).")
    return VERSION


def pick_java(minimum: int) -> str:
    for v in sorted(JAVA_DIRS):
        if v >= minimum and Path(JAVA_DIRS[v], "bin", "java").exists():
            return str(Path(JAVA_DIRS[v], "bin", "java"))
    best = max(JAVA_DIRS)
    return str(Path(JAVA_DIRS[best], "bin", "java"))


def write_properties() -> None:
    if IS_TERRARIA:
        return terraria.write_settings(KIND, SRV, PROPS, os.environ.get("MC_NAME", "World"))
    if IS_BEDROCK:
        return bedrock.write_settings(SRV, PROPS, BEDROCK)
    if IS_PUMPKIN:
        if PROPS.get("online-mode", True):
            pumpkin.repair_uuids(SRV)
        pumpkin.write_settings(SRV, PROPS, pumpkin_accounts().url)
        return write_icon()
    minekube_gate.undo(SRV)
    path = SRV / "server.properties"
    lines: list[str] = []
    seen = set()
    if path.exists():
        for ln in path.read_text(encoding="utf-8", errors="replace").splitlines():
            if "=" in ln and not ln.lstrip().startswith("#"):
                k = ln.split("=", 1)[0].strip()
                if k in PROPS:
                    lines.append(f"{k}={PROPS[k]}")
                    seen.add(k)
                    continue
            lines.append(ln)
    for k, v in PROPS.items():
        if k not in seen:
            lines.append(f"{k}={v}")
    # The tunnel forwards to 25565; never let a user setting move the port.
    lines = [ln for ln in lines if not ln.startswith(("server-port=", "query.port="))]
    lines.append("server-port=25565")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_icon()
    if software.KINDS[KIND]["folder"] == "plugins":
        allow_quick_joins()


def allow_quick_joins() -> None:
    """Paper lets one IP address log in once per 4 seconds. Through a tunnel all players have the same address, so
    friends who join together would be refused."""
    path = SRV / "bukkit.yml"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if "connection-throttle:" in text:
        text = re.sub(r"(?m)^(\s+connection-throttle:).*$", r"\1 -1", text)
    elif re.search(r"(?m)^settings:\s*$", text):
        text = re.sub(r"(?m)^settings:\s*$", "settings:\n  connection-throttle: -1", text, count=1)
    else:
        text += "settings:\n  connection-throttle: -1\n"
    path.write_text(text, encoding="utf-8")


def write_icon() -> None:
    """The picture in Minecraft's server list. A file that you put there yourself stays, also when an icon is drawn."""
    icon, ours = SRV / "server-icon.png", SRV / ".cubby-icon"
    if ICON and (ICON_IS_OWN or ours.exists() or not icon.exists()):
        icon.write_bytes(base64.b64decode(ICON))
        ours.touch()
    elif not ICON and ours.exists():
        icon.unlink(missing_ok=True)
        ours.unlink()


def set_line(path: Path, pattern: str, line: str, new_file: str) -> None:
    """Replaces the line that matches, or makes the file (the server fills in the rest)."""
    text = path.read_text(encoding="utf-8", errors="replace") if path.exists() else ""
    new, n = re.subn(rf"(?m)^{pattern}.*$", line, text)
    if not n:
        new = (text.rstrip("\n") + "\n" if text.strip() else "") + new_file
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(new, encoding="utf-8")


def minekube_plugin() -> Path:
    """The newest Minekube Connect plugin, and the settings it needs."""
    jar = None
    try:
        req = urllib.request.Request(f"{CONNECT_REPO}/latest", headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=20) as r:
            tag = r.url.rsplit("/", 1)[-1]
        if not re.fullmatch(r"v?[0-9][0-9.]*", tag):
            raise RuntimeError(f"unknown version {tag[:30]}")
        jar = JARS / f"minekube-{tag}.jar"
        if not jar.exists():
            set_state(step="Downloading Minekube Connect")
            download(f"{CONNECT_REPO}/download/{tag}/connect-spigot.jar", jar)
    except Exception as e:
        old = sorted(JARS.glob("minekube-*.jar"), key=lambda p: p.stat().st_mtime)
        if not old:
            raise RuntimeError(f"Minekube Connect could not be downloaded: {str(e)[:120]}") from e
        jar = old[-1]
    # Their service opens a second connection while a player joins. Paper would refuse that as too fast.
    set_line(SRV / "bukkit.yml", r"  connection-throttle:", "  connection-throttle: -1",
             "settings:\n  connection-throttle: -1\n")
    offline = f"allow-offline-mode-players: {str(not PROPS.get('online-mode', True)).lower()}"
    set_line(SRV / "plugins" / "connect" / "config.yml", "allow-offline-mode-players:", offline, offline + "\n")
    return jar


MINEKUBE_NOT = {"0.16.0": (26, 4)}  # plugin version -> the first Minecraft version it can't work on
MINEKUBE_BAD = JARS / "minekube-not.txt"  # the same, found out by a server that tried: "jar version" on each line


def minekube_failed() -> None:
    """The plugin could not start. The next start uses the proxy, until there is a newer plugin."""
    set_state(address_problem="Minekube does not work yet. Restart the server once. Until then, use the address shown here.")
    try:
        jar = max(JARS.glob("minekube-*.jar"), key=lambda p: software.vtuple(p.stem))
        with user.as_root(), MINEKUBE_BAD.open("a") as f:
            f.write(f"{jar.name} {state['version']}\n")
    except Exception as e:
        log(f"[manager] {e}")


gate = minekube_gate.Gate(BIN, log, download, http_json, user)


def minekube(command: list[str]) -> tuple[list[str], dict]:
    """The command that starts the server, with what Minekube needs, and environment variables for it."""
    gate.stop()
    version = str(state["version"])
    if ADDRESS != "minekube" or not software.can_use_minekube(KIND, version):
        set_state(minekube="")
        return command, {}
    name = os.environ.get("CONNECT_ENDPOINT", "")
    set_state(minekube=name)
    if key := os.environ.get("MC_MINEKUBE_KEY"):  # Cubby got the name with this one
        minekube_gate.save_key(SRV, key, KIND in software.MINEKUBE_PLUGIN)
    if jar := plugin_that_works(version):
        return command + add_plugin(jar), {}
    gate.on_refused = lambda: minekube_name_problem("belongs to someone else")
    gate.on_not_allowed = not_allowed
    try:
        BIN.mkdir(parents=True, exist_ok=True)
        options, more = gate.start(SRV, KIND, version, name, PROPS)
        return [command[0], *options, *command[1:]], more
    except Exception as e:
        log(f"[manager] The server starts without Minekube: {e}")
        why = str(e) if isinstance(e, minekube_gate.NotPossible) else "Minekube could not be started."
        set_state(address_problem=f"{why} Until then, use the address shown here.", minekube="")
        return command, {}


def minekube_name_problem(why: str) -> None:
    set_state(address_problem=f"This Minekube name {why}. Pick another name in the settings, "
                              "then restart the server. Until then, use the address shown here.")


def plugin_that_works(version: str) -> Path | None:
    if KIND not in software.MINEKUBE_PLUGIN:
        return None
    jar = minekube_plugin()
    limit = MINEKUBE_NOT.get(jar.stem.removeprefix("minekube-").removeprefix("v"))
    bad = MINEKUBE_BAD.read_text().splitlines() if MINEKUBE_BAD.exists() else []
    is_bad = f"{jar.name} {version}" in bad or (limit and software.vtuple(version) >= limit)
    return None if is_bad else jar


def full_command(base: list[str], again: bool = False) -> tuple[list[str], dict]:
    """The command that starts the server with everything Cubby adds to it, and environment variables for it.
    `again`: it ran before, so it must come back, also when something can't be added."""
    base = base + refused_plugin()
    try:
        command, more = minekube(base)
    except Exception as e:
        if not again:
            raise
        log(f"[manager] {e}")
        command, more = base, {}
        set_state(address_problem="Minekube could not be loaded. Until then, use the address shown here.", minekube="")
    command = other_versions(command)
    set_state(bedrock="")
    if not BEDROCK:
        return command, more
    if not IS_BEDROCK:
        try:
            set_state(step="Loading Bedrock support")
            for jar in bedrock.plugins(via.own_names(SRV / "plugins"), JARS, download, http_json):
                command = command + add_plugin(jar)
            more = {**more, **bedrock.geyser_settings(BEDROCK)}
        except Exception as e:  # Java players can still join
            log(f"[manager] The server starts without Bedrock support: {e}")
            set_state(address_problem="Bedrock players can't join now. Restart the server to try again.")
            return command, more
    bedrock.wait_for_port(stop_requested.is_set, log)
    set_state(bedrock=BEDROCK)
    return command, more


def other_versions(command: list[str]) -> list[str]:
    """Lets players with another version of Minecraft in."""
    version = str(state["version"])
    if not software.can_use_via(KIND, version):
        return command
    try:
        geyser = bedrock.needs_via(version, http_json) if BEDROCK else []
        if via.needed(KIND, version, JOINS, geyser):
            set_state(step="Loading other versions")
        jars = via.jars(KIND, version, JOINS, geyser, SRV, JARS, download, http_json)
    except Exception as e:  # players with the same version can still join
        log(f"[manager] The server starts without other versions of Minecraft: {e}")
        set_state(address_problem=f"Only Minecraft {version} can join now. Restart the server to try again.")
        return command
    if KIND != "fabric":
        return [*command, *(option for jar in jars for option in add_plugin(jar))]
    return minekube_gate.with_mods(command, jars) if jars else command


def commit_volume() -> None:
    saved_log.save()
    try:
        subprocess.run(["sync", str(DATA)], timeout=120)
    except Exception as e:
        log(f"[manager] volume sync failed: {e}")


def send(cmd: str) -> bool:
    p = proc
    if not p or p.poll() is not None or not p.stdin:
        return False
    try:
        p.stdin.write((cmd.strip() + "\n").encode())
        p.stdin.flush()
        return True
    except Exception:
        return False


JOIN_RE = re.compile(r"\]: (\w{2,16}) joined the game")
LEFT_RE = re.compile(r"\]: (\w{2,16}) left the game")
# Plugins can change or hide the two lines above. Minecraft always writes these.
LOGIN_RE = re.compile(r"\]: ([^\s\[]{1,40})\[.*?\] logged in with entity id")
LOST_RE = re.compile(r"\]: (\S{1,40}) lost connection: ")
LIST_RE = re.compile(r"There are (\d+) of a max of (\d+) players online:?\s*(.*)$")
# Lines in Minecraft's log that show how far it is. They only count forward.
START_LOG = (("Downloading mojang", 0.53, None), ("Applying patches", 0.56, None), ("Starting minecraft server version", 0.62, None),
             ("Preparing level", 0.72, "Loading the world"), ("Preparing start region", 0.8, None))
STOP_LOG = (("Stopping server", 0.25), ("Saving players", 0.35), ("Saving worlds", 0.45), ("All dimensions are saved", 0.65))
SPAWN_RE = re.compile(r"Preparing spawn area: (\d+)%")


def log_progress(line: str) -> None:
    if stop_requested.is_set():
        found = [(p, None) for text, p in STOP_LOG if text in line]
    elif ready.is_set():
        return
    elif m := SPAWN_RE.search(line):
        found = [(0.8 + 0.17 * min(100, int(m[1])) / 100, None)]
    else:
        found = [(p, step) for text, p, step in START_LOG if text in line]
    for p, step in found:
        with lock:
            state["progress"] = max(state["progress"], p)
            if step:
                state["step"] = step


DONE_RE = re.compile(r"\]: Done \(([0-9.]+)s\)!")
ANSWER_RE = re.compile(r"\]: (?:System chat: )?(.+)$")
if IS_PUMPKIN:
    JOIN_RE, LEFT_RE, DONE_RE, ANSWER_RE = pumpkin.JOIN_RE, pumpkin.LEFT_RE, pumpkin.DONE_RE, pumpkin.ANSWER_RE
LISTS = SRV / pumpkin.LISTS if IS_PUMPKIN else SRV  # where whitelist.json and the others are


def allow_first() -> None:
    """Names from the "New server" steps. Only once, so a player you remove later stays removed."""
    done = SRV / ".mcg_allowed"
    if ALLOW and not done.exists():
        for name in ALLOW:
            send(f"whitelist add {name}")
        done.touch()


# A very small plugin of our own (source: Refused.java, ChatPopup.java and Countdown.java, made with `javac --release 8`). This is the
# whole .jar. It leaves out a warning about chat, and asks Paper who the whitelist
# refused. The log does not always say it: a friend who comes in through Minekube has no name there.
PLUGIN = """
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
"""
OWN = "cubby-"  # the names of our own plugins in the plugins folder. The page shows them apart, see extras.py
CUBBY_RE = re.compile(r"^(?:\[[^\]]*\] ?)+: \[Cubby\] (Ready|Refused ([A-Za-z0-9_.]{1,20}) ([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}))\s*$")
told = threading.Event()  # that plugin is there, so the log is not needed


def add_plugin(jar: Path) -> list[str]:
    """A plugin of Cubby, next to your own ones. Before 1.16.5 Paper can only load it from the plugins folder."""
    if software.vtuple(str(state["version"])) >= (1, 16, 5):
        return [f"--add-plugin={jar}"]
    (SRV / "plugins").mkdir(exist_ok=True)
    shutil.copyfile(jar, SRV / "plugins" / f"{OWN}{jar.name.removeprefix(OWN)}")
    return []


def refused_plugin() -> list[str]:
    if software.KINDS[KIND]["folder"] != "plugins":
        return []
    for old in (SRV / "plugins").glob(f"{OWN}*.jar"):  # from the last start
        old.unlink()
    try:
        jar = JARS / "cubby-refused-3.jar"
        if not jar.exists():
            tmp = jar.with_suffix(".part")
            tmp.write_bytes(zlib.decompress(base64.b64decode(PLUGIN)))
            tmp.replace(jar)
        return add_plugin(jar)
    except Exception as e:  # the server starts without it too
        log(f"[manager] {e}")
        return []


# Without that plugin: "UUID of player Steve is ..." comes first, then "Disconnecting /1.2.3.4:0: You are not whitelisted", mostly without the
# name. Only lines of the server itself count: a chat message has the name of the player in front.
UUID_RE = re.compile(r"^(?:\[[^\]]*\] ?)+: UUID of player ([A-Za-z0-9_.]{1,20}) is ([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})\s*$")
REFUSED_RE = re.compile(r"^(?:\[[^\]]*\] ?)+: Disconnecting (\S+).*: You are not white-?listed on this server", re.I)
coming: dict[str, str] = {}  # name -> UUID, of players who are logging in now
asked: dict[str, tuple[str, float]] = {}  # name -> (UUID, when), refused by the whitelist
ASK_TIME = 180  # seconds that such a question stays


def ask_for(name: str, uuid: str) -> None:
    """Someone wants to join. Call it with the lock."""
    asked.pop(name, None)
    asked[name] = (uuid, time.time())
    for old in list(asked)[:-10]:  # the newest ones: strangers may try too
        del asked[old]


def asking() -> list[str]:
    """Who wants to join now. Call it with the lock."""
    for name in [n for n, (_, at) in asked.items() if time.time() - at > ASK_TIME]:
        del asked[name]
    return list(asked)


def whitelist_watch(line: str) -> None:
    if m := CUBBY_RE.search(line):
        told.set()
        if m[2]:
            with lock:
                ask_for(m[2], m[3])
        return
    if told.is_set():
        return
    if m := UUID_RE.search(line):
        with lock:
            coming.pop(m[1], None)
            coming[m[1]] = m[2]
            for old in list(coming)[:-10]:
                del coming[old]
    elif m := REFUSED_RE.search(line):
        with lock:
            if m[1] not in coming and PROPS.get("online-mode") is False and PLAYER_RE.fullmatch(m[1]):
                # Without account check, the UUID is made from the name. Only Paper writes it in the log then.
                coming[m[1]] = pumpkin.offline_uuid(m[1])
            if not coming:
                return
            name = m[1] if m[1] in coming else list(coming)[-1]
            uuid = coming.pop(name)
            ask_for(name, uuid)


def whitelist_file(change) -> bool:
    """Changes whitelist.json by UUID. The commands look a name up at Mojang, which does not know Bedrock players."""
    path = LISTS / "whitelist.json"
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        rows = []
    new = path.with_suffix(".tmp")
    new.write_text(json.dumps(change(rows), indent=2), encoding="utf-8")
    new.replace(path)
    return send("whitelist reload")


def not_allowed(name: str, uuid: str) -> None:
    with lock:
        ask_for(name, uuid)


@functools.cache
def pumpkin_accounts() -> pumpkin.Accounts:
    def came(name: str, uuid: str) -> None:
        if whitelist_is_on and pumpkin.must_ask(SRV, uuid):
            not_allowed(name, uuid)
    return pumpkin.Accounts(came)


def allow_asked(name: str) -> tuple[bool, str]:
    with lock:
        uuid = asked[name][0] if name in asking() else ""
    if not uuid:
        return False, "This player has to try to join again"
    try:
        ok = whitelist_file(lambda rows: [e for e in rows if e.get("uuid") != uuid] + [{"uuid": uuid, "name": name}])
    except Exception as e:
        return False, f"The whitelist can't be changed: {str(e)[:100]}"
    if not ok:
        return False, "The server is not answering"
    log(f"[manager] {name} is on the whitelist now.")
    with lock:
        asked.pop(name, None)
    return True, "Allowed"


def bedrock_uuid(name: str) -> str:
    """The UUID of a whitelisted player without a Java account (those have version 4)."""
    try:
        rows = json.loads((LISTS / "whitelist.json").read_text(encoding="utf-8"))
        return next((e["uuid"] for e in rows if e.get("name") == name and e["uuid"][14] != "4"), "")
    except Exception:
        return ""


player_list = terraria.PlayerList()


def terraria_reader() -> None:
    """Like reader(), for the log of Terraria."""
    making = 0  # how many steps of a new world are done
    for raw in iter(proc.stdout.readline, b""):
        line = terraria.clean(ANSI_RE.sub("", raw.decode("utf-8", errors="replace")))
        if m := terraria.PERCENT_RE.match(line):
            if m[1] and not stop_requested.is_set():
                set_state(step="Making the world", progress=0.55 + 0.4 * float(m[1]) / 100)
            continue
        if line == "Finding Mods..." and not stop_requested.is_set():
            set_state(step="Loading the mods", progress=0.52)
        if line.startswith("Creating world"):
            making = 1
        elif making and not ready.is_set() and not stop_requested.is_set():  # TShock has no percent for all of it
            making += 1
            with lock:
                state.update(step="Making the world", progress=max(state["progress"], 0.55 + 0.4 * min(1, making / terraria.WORLD_STEPS)))
        is_answer, names = player_list.read(line)
        if names is not None:
            with lock:
                state["players"] = names
                if names:
                    state["last_player_at"] = time.time()
        if is_answer or not line:
            continue
        log(line)
        if m := terraria.NOT_LOADED_RE.match(line):
            set_state(address_problem=f"{m[1][:120]} did not load, so the server runs without it. The log says why.")
        if line == terraria.READY:
            ready.set()
            if not stop_requested.is_set():
                set_state(status="running", step="Running", ready_at=time.time(), last_player_at=time.time(),
                          max_players=int(PROPS.get("max-players") or 8))
        elif m := terraria.JOIN_RE.match(line) or terraria.LEFT_RE.match(line):
            with lock:
                others = [name for name in state["players"] if name != m[1]]
                state["players"] = others if m.re is terraria.LEFT_RE else [*others, m[1]]
                state["last_player_at"] = time.time()


bedrock_copy: dict[str, int] = {}  # what a backup may copy now, see bedrock.files_to_copy()
bedrock_can_copy = threading.Event()


def bedrock_reader() -> None:
    """Like reader(), for the log of Microsoft's server."""
    global whitelist_is_on, bedrock_copy
    files_next = False
    for raw in iter(proc.stdout.readline, b""):
        line = re.sub("§.", "", ANSI_RE.sub("", raw.decode("utf-8", errors="replace"))).rstrip()
        if files_next:  # only for Cubby
            files_next = False
            bedrock_copy = bedrock.files_to_copy(line)
            bedrock_can_copy.set()
            continue
        files_next = bedrock.COPY_NOW in line
        if files_next or not line:
            continue
        log(line)
        if bedrock.READY_RE.match(line):
            ready.set()
            if not stop_requested.is_set():
                set_state(status="running", step="Running", ready_at=time.time(), last_player_at=time.time(),
                          max_players=int(PROPS.get("max-players") or 10))
        elif m := bedrock.ALLOWLIST_RE.match(line):
            whitelist_is_on = m[1] == "on"
        elif m := bedrock.JOIN_RE.match(line) or bedrock.LEFT_RE.match(line):
            with lock:
                others = [name for name in state["players"] if name != m[1]]
                state["players"] = others if m.re is bedrock.LEFT_RE else [*others, m[1]]
                state["last_player_at"] = time.time()
            try:
                bedrock.remember(SRV, m[1], m[2])
            except OSError as e:
                log(f"[manager] {e}")


def hold_bedrock_world() -> dict[str, int]:
    """Its world is a database, so for a backup the server tells which part of each file is complete."""
    send("save hold")
    for _ in range(20):
        bedrock_can_copy.clear()
        send("save query")
        if bedrock_can_copy.wait(1.5):
            return bedrock_copy
    raise RuntimeError("The server does not answer.")


def reader() -> None:
    global whitelist_is_on
    assert proc and proc.stdout
    not_needed = quiet.Quiet()
    for raw in iter(proc.stdout.readline, b""):
        line = ANSI_RE.sub("", raw.decode("utf-8", errors="replace")).rstrip()  # Paper also colors the names of players
        if IS_PUMPKIN:
            if m := re.search(r"Whitelist is now turned (on|off)", line):
                whitelist_is_on = m[1] == "on"
        if own_list.is_set() and LIST_RE.search(line):
            own_list.clear()  # Cubby asked for this, nobody has to see it
        elif CUBBY_RE.search(line):
            pass  # only for Cubby
        elif not not_needed.hides(line):
            log(line)
        log_progress(line)
        whitelist_watch(line)
        if m := DONE_RE.search(line):
            if not ready.is_set():
                allow_first()
            ready.set()
            if not stop_requested.is_set():  # a stop during the start stays "stopping"
                set_state(status="running", step="Running", ready_at=time.time(), last_player_at=time.time())
        elif "[connect]" in line and (m := re.search("rejected the endpoint token|invalid endpoint name", line)):
            why = "is not allowed" if "invalid" in m[0] else "belongs to someone else"
            minekube_name_problem(why)
        elif "[connect] Failed to inject the packet listener" in line:
            minekube_failed()
        elif m := LOGIN_RE.search(line) or JOIN_RE.search(line):
            with lock:
                if m.group(1) not in state["players"]:
                    state["players"].append(m.group(1))
                state["last_player_at"] = time.time()
        elif m := LOST_RE.search(line) or LEFT_RE.search(line):
            with lock:
                if m.group(1) in state["players"]:
                    state["players"].remove(m.group(1))
                state["last_player_at"] = time.time()
        elif m := LIST_RE.search(line):
            names = [n.strip() for n in m.group(3).split(",") if n.strip()]
            with lock:
                state["players"] = names
                state["max_players"] = int(m.group(2))
                if names:
                    state["last_player_at"] = time.time()


def java_heap_mb(pid: int, tmp: str = "/tmp") -> int | None:
    """Asks Java how much memory the game uses. The image has no jcmd, so this talks to Java's own socket."""
    sock = Path(tmp, f".java_pid{pid}")
    if not sock.exists():
        ask = Path(tmp, f".attach_pid{pid}")
        ask.touch()  # with this file there, SIGQUIT opens the socket (without it: a thread dump in the log)
        try:
            os.kill(pid, signal.SIGQUIT)
            for _ in range(50):
                if sock.exists():
                    break
                time.sleep(0.1)
        finally:
            ask.unlink(missing_ok=True)
    with socket.socket(socket.AF_UNIX) as s:
        s.settimeout(5)
        s.connect(str(sock))
        s.sendall(b"1\0jcmd\0GC.heap_info\0\0\0")
        out = b""
        while part := s.recv(4096):
            out += part
    m = re.search(rb"heap.*?used (\d+)K", out, re.S)
    return int(m.group(1)) // 1024 if m else None


def program_mb(pid: int) -> int:
    return int(re.search(r"VmRSS:\s+(\d+)", Path(f"/proc/{pid}/status").read_text())[1]) // 1024


def usage_watch(pid: int) -> None:
    """CPU and memory for the dashboard. Must never disturb the server: memory stops after one failure."""
    ready.wait()
    mine = proc
    tick = os.sysconf("SC_CLK_TCK")
    last = None
    ask_java = True
    while not stop_requested.is_set() and mine and proc is mine and mine.poll() is None:
        try:
            f = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
            now = (time.time(), (int(f[11]) + int(f[12])) / tick)
            if last:
                set_state(cpu_used=round((now[1] - last[1]) / (now[0] - last[0]), 2))
            last = now
        except Exception:
            set_state(cpu_used=None)
        if ask_java:
            try:
                set_state(mem_used=program_mb(pid) if IS_PUMPKIN or not IS_JAVA else java_heap_mb(pid))
            except Exception as e:
                ask_java = False
                set_state(mem_used=None)
                log(f"[manager] Memory use is not available: {str(e)[:100]}")
        stop_requested.wait(5)


def more_time() -> float:
    """One hour more. Gives the new end, or 0 when that is not possible."""
    global DEADLINE
    with lock:
        if stop_requested.is_set() or not DEADLINE or DEADLINE >= LATEST:
            return 0
        DEADLINE = state["deadline"] = min(DEADLINE + 3600, LATEST)
        ending.asked, ending.room = False, ""  # that room closes by itself
    log("[manager] One hour more")
    show_end()
    return DEADLINE


def show_end() -> None:
    """The time left in the list of players (Tab). Our plugin does it, so not every kind has it."""
    left = DEADLINE - time.time()
    if left <= 0 or not told.is_set():
        return
    if not ending.shown:  # warn_players() asks again, for when you change it
        ending.restarts = bool(ask_home("may-restart").get("ok"))
    now = (DEADLINE, ending.restarts, state["ready_at"])
    if now != ending.shown:
        ending.shown = now
        send(f"cubby-end {left:.0f} {ending.verb().capitalize()}")


def ask_home(what: str, timeout: float = 20) -> dict:
    """Asks the dashboard about the restart at the end, see dashboard/end_of_run.py. {}: no answer."""
    if not HOME:
        return {}
    question = urllib.request.Request(f"{HOME}/api/end-of-run/{SID}/{what}", data=b"{}", headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json", "User-Agent": UA})
    try:
        with urllib.request.urlopen(question, timeout=timeout) as answer:
            return json.load(answer)
    except Exception as e:
        print(f"[manager] no answer from Cubby: {type(e).__name__}", flush=True)
        return {}


class Ending:
    """What happens at the end of the longest run."""

    restarts = False
    room = ""  # where the players wait
    asked = False  # for the room
    shown = None  # the last thing that show_end() said

    def ask_room(self) -> None:
        if not self.asked:
            self.asked = True
            threading.Thread(target=self._open_room, daemon=True).start()

    def _open_room(self) -> None:
        self.room = str(ask_home("room", 60).get("address") or "")

    def verb(self) -> str:
        return "restarts" if self.restarts else "stops"


ending = Ending()


def let_players_wait() -> None:
    """The server comes back on a new machine. Players go to the waiting room, and from there to the new server."""
    with lock:
        names = [name for name in state["players"] if re.fullmatch(r"[A-Za-z0-9_]{1,16}", name)]  # .name: from Bedrock
    version = [int(n) for n in re.findall(r"\d+", str(state["version"]))]
    can_wait = IS_JAVA and version >= [1, 20, 5]  # since then a server can send players to another address
    end = time.time() + 15  # when somebody came in just now, the room is still opening
    while can_wait and not ending.room and time.time() < end:
        time.sleep(0.5)
    if can_wait and ending.room:
        host, _, port = ending.room.rpartition(":")
        for name in names:
            send(f"transfer {host} {port} {name}")
        time.sleep(3)
    if IS_JAVA:  # who is still here has a game that can't wait
        where = "the same address" if ADDRESS in ("playit", "minekube") else "the new address"
        send(f"kick @a The server restarts. Join again in a minute with {where}.")
        time.sleep(0.5)


WARN_AT = (30, 20, 15, 10, 5, 3, 1)  # minutes before the max run time
COUNT_FROM = 20  # seconds


def warn_players(left: float, warned: set[int]) -> None:
    """Says in the chat that the server stops soon. `warned`: what is said already."""
    warned -= {minutes for minutes in WARN_AT if left > minutes * 60}  # there is more time again
    due = {minutes for minutes in WARN_AT if 0 < left <= minutes * 60} - warned
    if due:
        warned |= due
        minutes = min(due)
        ending.restarts = bool(ask_home("may-restart").get("ok"))  # you can change it at any time
        if minutes == 1 and ending.restarts:
            ending.ask_room()
        send(f"say This server {ending.verb()} in {minutes} minute{'s' if minutes > 1 else ''}. The world is saved.")


def count_down() -> bool:
    """The last seconds. False when it does not have to stop any more: there is more time, or it stops already."""
    said = 0
    while (left := DEADLINE - time.time()) > 0:
        if stop_requested.is_set() or left > COUNT_FROM + 1:
            return False
        seconds = math.ceil(left)
        if seconds != said:
            said = seconds
            if seconds in (20, 10, 5, 4, 3, 2, 1):
                send(f"say {ending.verb().capitalize()} in {seconds}")
            if not IS_TERRARIA:  # above the items in your hand, so it is never in the way
                text = f"Server {ending.verb()} in {seconds}"
                send("title @a actionbar " + (json.dumps({"text": text}) if IS_JAVA else text))
        time.sleep(0.1)
    return True


def idle_watch() -> None:
    wait = 30.0
    warned: set[int] = set()
    last_running = time.time()
    while not stop_requested.is_set():
        time.sleep(wait)
        with lock:
            running = state["status"] == "running"
            players = len(state["players"])
            idle_for = time.time() - state["last_player_at"]
        if running:
            last_running = time.time()
        elif time.time() - last_running > LONGEST_START_S:
            log(f"[manager] {GAME} is not ready after {LONGEST_START_S // 60} min. Stopping to save credit.")
            request_stop()
            return
        # The pages count down to this moment, so do not look 30 s too late.
        left = [IDLE_MIN * 60 - idle_for] if players == 0 and IDLE_MIN > 0 else []
        if DEADLINE:
            until_end = DEADLINE - time.time()
            left += [until_end, *(x for minutes in WARN_AT if (x := until_end - minutes * 60) > 0)]
            if until_end > COUNT_FROM:
                left.append(until_end - COUNT_FROM)
            if running:
                show_end()
            if running and players:
                warn_players(until_end, warned)
                if until_end <= COUNT_FROM and not count_down():
                    ending.asked, ending.room = False, ""
                    wait = 1.0
                    continue
        wait = min([30.0, *(max(1.0, x + 0.2) for x in left)])
        if running and DEADLINE and time.time() > DEADLINE:
            with lock:
                players = len(state["players"])
            comes_back = bool(players and ending.asked and ask_home("restart").get("ok"))
            log(f"[manager] The longest run is over. {'It goes on, on a new machine' if comes_back else 'Saving and stopping'}.")
            send(f"say The server saves the world and {'restarts' if comes_back else 'stops'}.")
            request_stop(comes_back)
            return
        if running:
            if IS_TERRARIA:
                send(player_list.ask())
            elif IS_JAVA:
                own_list.set()
                send("list")  # keeps the player list exact
            if players == 0 and IDLE_MIN > 0 and idle_for > IDLE_MIN * 60:
                log(f"[manager] No players for {IDLE_MIN:g} min. Stopping to save credit.")
                request_stop()
                return


def request_stop(comes_back: bool = False) -> None:
    if stop_requested.is_set():
        return
    stop_requested.set()
    set_state(status="stopping", step="Saving the world", progress=0.1)

    def work():
        if comes_back:
            let_players_wait()
        _stop()

    threading.Thread(target=work, daemon=True).start()


def restart(body: dict) -> bool:
    """Only Minecraft starts again, in the same container: much faster than stop and start. main() starts it."""
    global BEDROCK, JOINS, PROPS, ADDRESS, VERSION, MODS, IDLE_MIN, ICON, ICON_IS_OWN, whitelist_is_on
    with lock:
        if stop_requested.is_set() or restarting.is_set() or not ready.is_set() or state["backup"]:
            return False
        restarting.set()
        ready.clear()
        state.update(status="starting", step="Restarting", progress=0.1, players=[], ready_at=None,
                     address_problem=None, cpu_used=None, mem_used=None)
    PROPS = body.get("props") or PROPS
    whitelist_is_on = bool(PROPS.get("white-list"))
    VERSION = str(body.get("version") or VERSION)
    MODS = body.get("mods", MODS)
    ICON = str(body.get("icon", ICON) or "")
    ICON_IS_OWN = bool(body.get("icon_is_own", ICON_IS_OWN))
    IDLE_MIN = float(body.get("idle_min") or 0)
    set_state(idle_min=IDLE_MIN)
    start_playit(str(body.get("secret") or ""))
    ADDRESS = str(body.get("address") or "modal")
    BEDROCK = str(body.get("bedrock") or "")
    JOINS = body.get("joins") or {}
    os.environ["CONNECT_ENDPOINT"] = str(body.get("name") or "")  # read by the Minekube plugin
    os.environ["MC_MINEKUBE_KEY"] = str(body.get("minekube_key") or "")
    log(f"[manager] Restarting {GAME} with the new settings.")

    def work():
        old = proc
        send(f"{'kick @a' if IS_JAVA else 'say'} The server restarts. Join again in a minute.")
        end = time.time() + 90
        next_try = 0.0
        while old.poll() is None and time.time() < end:
            if time.time() >= next_try:
                send(STOP)
                next_try = time.time() + 5
            time.sleep(0.3)
        if old.poll() is None:
            log("[manager] Server did not stop in 90 s, killing it.")
            old.kill()

    threading.Thread(target=work, daemon=True).start()
    return True


def interrupt() -> None:
    """Modal needs this machine: we have ~30 s. Modal then starts the server again elsewhere."""
    if stop_requested.is_set():
        return  # already saving and stopping
    stop_requested.set()
    interrupted.set()
    with lock:
        players = len(state["players"])
    set_state(status="stopping", step="Modal needs this machine. Saving the world", progress=0.1)
    log("[manager] Modal interrupts this machine (not a crash). Saving the world; the server starts again by itself.")
    if not proc:
        commit_volume()
        os._exit(1)
    if ready.is_set():
        where = "the same address" if ADDRESS in ("playit", "minekube") else "the new address from the dashboard"
        if players and not IS_TERRARIA:
            if IS_JAVA:
                send('title @a title {"text":"Server is moving","color":"yellow"}')
            send(f"say This server moves to another machine. The world is saved. Join again in 1-2 minutes with {where}.")
        if not IS_BEDROCK:  # that one saves when it stops
            send(SAVE)
        if players and IS_JAVA:
            time.sleep(6)  # time to read it
            send(f"kick @a Server is moving to another machine. World saved. Join again in 1-2 minutes with {where}.")
    _stop(limit=14)


def _stop(limit: float = 90) -> None:
    """Saves and stops Minecraft, also while it is still loading."""
    if not proc:
        return  # main() sees stop_requested and does not start it
    deadline = time.time() + limit
    set_state(stop_at=time.time(), stop_limit=limit)
    if ready.is_set():
        # Again every 5 s: a command in the first tick after loading can fail inside Minecraft.
        next_try = 0.0
        while proc.poll() is None and time.time() < deadline:
            if time.time() >= next_try:
                send(STOP)
                next_try = time.time() + 5
            time.sleep(0.5)
    else:
        log("[manager] Stopped while starting.")
        proc.terminate()  # no commands yet; Minecraft saves and closes on this signal too
        while proc.poll() is None and time.time() < deadline:
            time.sleep(0.5)
    if proc.poll() is None:
        log(f"[manager] Server did not stop in {limit:g} s, killing it.")
        set_state(killed=True, step="Not answering, ended by force")
        proc.kill()


def backup(label: str = "") -> str:
    """Zip the world folders into backups/. Pauses saving while the server runs."""
    running = proc is not None and proc.poll() is None and state["status"] == "running"
    set_state(backup=1, backup_error=None)
    try:
        complete = {}  # only for Bedrock: file -> how much of it is good
        if running and IS_BEDROCK:
            complete = {SRV / "world" / name: size for name, size in hold_bedrock_world().items()}
        elif running:
            if IS_JAVA:
                send("save-off")
            send(SAVE)
            time.sleep(4)
        bdir = SRV / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y-%m-%d_%H-%M-%S") + (f"_{label}" if label else "") + ".zip"
        for old in bdir.glob("*.part"):  # the server was stopped in the middle of that one
            old.unlink(missing_ok=True)
        tmp = bdir / (name + ".part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            files = [f for d in WORLD_DIRS for f in (SRV / d).rglob("*") if own_user.is_real(f) and f.name != "session.lock"]
            if complete:
                files = [f for f in files if f in complete or f.parent.name != "db"]
            total = sum(f.stat().st_size for f in files) or 1
            done = 0
            for f in files:
                if f in complete:
                    z.writestr(str(f.relative_to(SRV)), f.read_bytes()[:complete[f]])
                else:
                    z.write(f, f.relative_to(SRV))
                done += f.stat().st_size
                set_state(backup=max(1, min(95, int(95 * done / total))))
        tmp.replace(bdir / name)
        log(f"[manager] Backup saved: {name}")
        return name
    except Exception as e:
        set_state(backup_error=str(e)[:200])
        raise
    finally:
        if running and not IS_TERRARIA:
            send("save-on" if IS_JAVA else "save resume")
        commit_volume()
        set_state(backup=None)  # last: the page looks for the new file now


def backup_watch() -> None:
    """A backup every so many hours, but only when somebody played since the last one."""
    folder = SRV / "backups"
    made = sorted(folder.glob("*_auto.zip"))
    last = made[-1].stat().st_mtime if made else 0.0
    not_before = time.time() + 600  # not while everybody comes in
    played = False
    while not stop_requested.wait(30):
        with lock:
            played = played or bool(state["players"])
            is_quiet = ready.is_set() and not restarting.is_set() and not state["backup"]
        now = time.time()
        is_almost_over = DEADLINE and DEADLINE - now < 300
        if not (BACKUP_HOURS and played and is_quiet) or is_almost_over or now < max(not_before, last + BACKUP_HOURS * 3600):
            continue
        try:
            backup("auto")
            last, played = now, False
            delete_old_backups(folder)
        except Exception as e:
            log(f"[manager] The automatic backup failed: {e}")
            not_before = now + 1800


def delete_old_backups(folder: Path) -> None:
    """Keeps the newest 5 automatic backups, and the last one of each of the last 7 days. Never touches your own."""
    made = sorted(folder.glob("*_auto.zip"), reverse=True)
    of_day: dict[str, Path] = {}
    for file in made:
        of_day.setdefault(file.name[:10], file)
    keep = {*made[:5], *list(of_day.values())[:7]}
    for file in made:
        if file not in keep:
            file.unlink(missing_ok=True)
    commit_volume()


PLAYER_RE = re.compile(r"[A-Za-z0-9_.]{1,20}")
PLAYER_CMDS = {
    "op": "op {}", "deop": "deop {}", "kick": "kick {}", "ban": "ban {}", "unban": "pardon {}",
    "whitelist-add": "whitelist add {}", "whitelist-remove": "whitelist remove {}",
    "whitelist-on": "whitelist on", "whitelist-off": "whitelist off",
}


whitelist_is_on = bool(PROPS.get("white-list"))  # only for Pumpkin and Bedrock. The others write it in server.properties


def players_mark() -> str:
    """Another value when someone joins or leaves, or when one of the lists changes."""
    with lock:
        seen = [state["status"], *state["players"], "", *asking(), str(whitelist_is_on)]
    for name in ("ops.json", "whitelist.json", "banned-players.json", "server.properties", "banlist.txt", "allowlist.json", "permissions.json"):
        try:
            seen.append(str((LISTS if name in ("ops.json", "whitelist.json", "banned-players.json") else SRV).joinpath(name).stat().st_mtime_ns))
        except OSError:
            seen.append("")
    return hashlib.sha1("|".join(seen).encode()).hexdigest()[:16]


def player_lists() -> dict:
    """Names in Minecraft's own files (the server writes them right after a command)."""
    if IS_TERRARIA:
        return {"ops": [], "whitelist": [], "whitelist_on": False, "banned": terraria.banned(SRV)}
    if IS_BEDROCK:
        return {**bedrock.player_lists(SRV), "whitelist_on": whitelist_is_on}
    out = {}
    for key, name in (("ops", "ops.json"), ("whitelist", "whitelist.json"), ("banned", "banned-players.json")):
        try:
            out[key] = [str(e.get("name")) for e in json.loads((LISTS / name).read_text(encoding="utf-8")) if e.get("name")]
        except Exception:
            out[key] = []
    if ALLOW and not (SRV / ".mcg_allowed").exists():  # they get on it when the first start is done
        known = {name.lower() for name in out["whitelist"]}
        out["whitelist"] += [name for name in ALLOW if name.lower() not in known]
    try:
        out["whitelist_on"] = whitelist_is_on if IS_PUMPKIN else "white-list=true" in (SRV / "server.properties").read_text(encoding="utf-8").splitlines()
    except Exception:
        out["whitelist_on"] = False
    return out


def player_action(action: str, name: str) -> tuple[bool, str]:
    """Runs one command and returns what the server answered."""
    if IS_TERRARIA:
        return terraria_player_action(action, name)
    if IS_BEDROCK:
        return bedrock_player_action(action, name)
    if action not in PLAYER_CMDS and action not in ("allow", "refuse"):
        return False, "Unknown action"
    if "{}" in PLAYER_CMDS.get(action, "{}") and not PLAYER_RE.fullmatch(name):
        return False, "This is not a valid player name"
    if action == "refuse":  # only takes the question away: when they try again, it comes back
        with lock:
            asked.pop(name, None)
        return True, "Hidden"
    if not ready.is_set() or stop_requested.is_set():
        return False, "The server is not ready"
    if action == "allow":
        return allow_asked(name)
    if action == "whitelist-remove" and (uuid := bedrock_uuid(name)):
        ok = whitelist_file(lambda rows: [e for e in rows if e.get("uuid") != uuid])
        return ok, "Removed" if ok else "The server is not answering"
    cmd = PLAYER_CMDS[action].format(name)
    log(f"> {cmd}")
    with lock:
        start = log_seq
    if not send(cmd):
        return False, "The server is not answering"
    end = time.time() + 5  # new names are looked up at Mojang first
    while time.time() < end:
        time.sleep(0.15)
        with lock:
            new = [t for n, t in log_lines if n > start]
        for t in new:
            m = ANSWER_RE.search(t)
            if re.search(r"lost connection|(joined|left) the game|logged in with|UUID of player", t):
                continue  # about this player, but no answer
            if m and not LIST_RE.search(t) and re.search(re.escape(name) if name else "whitelist", t, re.I) or m and re.search(
                    r"does not exist|Couldn't find profile|Nothing changed|already|not banned|not whitelisted|No player was found|error occurred", t):
                if re.search(r"does not exist|Couldn't find profile", t):
                    return False, f"There is no player called {name}"
                bad = re.search(r"No player was found|error occurred", t)
                return not bad, m.group(1)[:200]
    return True, "Sent. See the console for the answer."


def terraria_player_action(action: str, name: str) -> tuple[bool, str]:
    if not terraria.NAME_RE.fullmatch(name):
        return False, "This is not a valid player name"
    if not ready.is_set() or stop_requested.is_set():
        return False, "The server is not ready"
    if action == "unban" and KIND != "tshock":
        terraria.unban(SRV, name)
        return True, "Unbanned"
    with lock:
        if name not in state["players"]:
            return False, "This player is not online"
    command = terraria.player_command(KIND, action, name)
    if not command:
        return False, "Unknown action"
    log(f"> {command}")
    return (True, "Done") if send(command) else (False, "The server is not answering")


BEDROCK_CMDS = {"kick": 'kick "{}"', "whitelist-add": 'allowlist add "{}"', "whitelist-remove": 'allowlist remove "{}"',
                "whitelist-on": "allowlist on", "whitelist-off": "allowlist off"}


def bedrock_player_action(action: str, name: str) -> tuple[bool, str]:
    if action not in BEDROCK_CMDS and action not in ("op", "deop"):
        return False, "Unknown action"
    if action not in ("whitelist-on", "whitelist-off") and not bedrock.NAME_RE.fullmatch(name):
        return False, "This is not a valid player name"
    if not ready.is_set() or stop_requested.is_set():
        return False, "The server is not ready"
    with lock:
        if action == "kick" and name not in state["players"]:
            return False, "This player is not online"
    if action in ("op", "deop"):
        if not bedrock.set_operator(SRV, name, action == "op"):
            return False, "This player has to join once first"
        command = "permission reload"
    else:
        command = BEDROCK_CMDS[action].format(name)
    log(f"> {command}")
    if not send(command):
        return False, "The server is not answering"
    time.sleep(0.4)  # it writes the list a moment later
    return True, "Done"


class Api(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _auth(self) -> bool:
        if self.headers.get("Authorization", "") == f"Bearer {TOKEN}":
            return True
        self._json({"ok": False, "error": "unauthorized"}, 401)
        return False

    def _json(self, obj, code=200):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def _body(self) -> dict:
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return {}

    def do_GET(self):
        if self.path == "/healthz":
            return self._json({"ok": True})
        if not self._auth():
            return
        if self.path.startswith("/api/state"):
            with lock:
                s = dict(state, players=list(state["players"]), now=time.time())
            s["mark"] = players_mark()
            return self._json(s)
        if self.path.split("?")[0] == "/api/players":
            m = re.search(r"since=([0-9a-f]+)", self.path)
            end = time.time() + 20
            while m and players_mark() == m.group(1) and time.time() < end and not stop_requested.is_set():
                time.sleep(0.25)  # the page waits here, so it hears about a join at once
            mark = players_mark()
            with lock:
                online, waiting = list(state["players"]), asking()
            lists = player_lists()
            waiting = [n for n in reversed(waiting) if n not in online and n not in lists["whitelist"]] if lists["whitelist_on"] else []
            return self._json({"ok": True, "v": mark, "online": online, "asked": waiting, **lists})
        if self.path.startswith("/api/log"):
            m = re.search(r"since=(\d+)", self.path)
            since = int(m.group(1)) if m else 0
            with log_news:
                if "wait=1" in self.path and log_news.wait_for(lambda: log_seq != since, timeout=20):
                    log_news.wait_for(lambda: False, timeout=0.05)  # lines come in groups: send them together
                lines = [(n, t) for n, t in log_lines if n > since][-1000:]
                last = log_seq
            return self._json({"seq": last, "lines": lines, "boot": BOOT_ID, "live": True})
        self._json({"ok": False, "error": "not found"}, 404)

    def do_POST(self):
        global BACKUP_HOURS
        if not self._auth():
            return
        body = self._body()
        if self.path == "/api/cmd":
            cmd = str(body.get("cmd") or "").strip()[:500]
            if not cmd:
                return self._json({"ok": False, "error": "empty command"}, 400)
            log(f"> {cmd}")
            ok = send(cmd)
            return self._json({"ok": ok}, 200 if ok else 409)
        if self.path == "/api/players":
            ok, text = player_action(str(body.get("action") or ""), str(body.get("name") or "").strip())
            return self._json({"ok": ok, "text": text, **({} if ok else {"error": text})}, 200 if ok else 409)
        if self.path == "/api/playit":  # connected or disconnected while the server runs
            secret = str(body.get("secret") or "").strip()
            if secret and not re.fullmatch(r"[A-Za-z0-9_-]{16,200}", secret):
                return self._json({"ok": False, "error": "bad key"}, 400)
            address = str(body.get("address") or "")[:120]
            if secret and address:
                set_state(playit_step="start")
            threading.Thread(target=start_playit, args=(secret, address), daemon=True).start()
            return self._json({"ok": True})
        if self.path == "/api/restart":
            ok = restart(body)
            return self._json({"ok": ok, "error": "" if ok else "The server is busy. Try again in a moment."}, 200 if ok else 409)
        if self.path == "/api/more-time":
            end = more_time()
            return self._json({"ok": bool(end), "deadline": end, "error": "" if end else "Modal stops a machine after 24 hours"},
                              200 if end else 409)
        if self.path == "/api/backup-hours":
            BACKUP_HOURS = float(body.get("hours") or 0)
            return self._json({"ok": True})
        if self.path == "/api/stop":
            request_stop()
            return self._json({"ok": True})
        if self.path == "/api/backup":
            if state["backup"]:
                return self._json({"ok": False, "error": "backup already running"}, 409)
            set_state(backup=1, backup_error=None)  # now, so the page never sees "no backup" first
            threading.Thread(target=backup, args=(str(body.get("label") or "")[:30],), daemon=True).start()
            return self._json({"ok": True})
        self._json({"ok": False, "error": "not found"}, 404)


playit_proc = None
playit_lock = threading.Lock()


def srv_target(host: str) -> tuple[str, int]:
    """Where Minecraft really connects for an address without a port."""
    if ":" in host:
        name, port = host.rsplit(":", 1)
        return name, int(port)
    try:
        for a in http_json(f"https://dns.google/resolve?name=_minecraft._tcp.{host}&type=SRV").get("Answer") or []:
            if a.get("type") == 33:
                _, _, port, name = a["data"].split()
                return name.rstrip("."), int(port)
    except Exception:
        pass
    return host, 25565


def answers(host: str, port: int) -> bool:
    """Asks for the server list entry, the same as Minecraft does. Terraria: says hello, and any answer is good."""
    name = host.encode()
    hello = b"\x00\xff\xff\xff\xff\x0f" + bytes([len(name)]) + name + port.to_bytes(2, "big") + b"\x01"
    hello = b"\x0c\x00\x01\x08Terraria" if IS_TERRARIA else bytes([len(hello)]) + hello + b"\x01\x00"
    try:
        with socket.create_connection((host, port), timeout=4) as c:
            c.settimeout(4)
            c.sendall(hello)
            return bool(c.recv(1))
    except OSError:
        return False


def test_playit(address: str) -> None:
    """Until friends can really join, at most a minute."""
    set_state(playit_step="test")
    end = time.time() + 60
    while time.time() < end and PLAYIT_SECRET and not stop_requested.is_set():
        if bedrock.answers(address) if IS_BEDROCK else answers(*srv_target(address)):
            log(f"[manager] {address} works.")
            break
        time.sleep(1)
    set_state(playit_step="")


def start_playit(secret: str | None = None, address: str = "") -> None:
    """Starts the agent; with a new secret, the old agent stops first ("" only stops it)."""
    global PLAYIT_SECRET, ADDRESS, playit_proc
    with playit_lock:
        if secret is not None:
            if secret == PLAYIT_SECRET and playit_proc and playit_proc.poll() is None:
                ADDRESS = "playit"
                set_state(playit_step="")
                return
            if playit_proc and playit_proc.poll() is None:
                with user.as_root():
                    playit_proc.terminate()
                log("[manager] playit.gg agent stopped.")
            playit_proc = None
            PLAYIT_SECRET, ADDRESS = secret, ("playit" if secret else "modal")
        if PLAYIT_SECRET:
            with user.as_root():
                _start_playit()
    if address and PLAYIT_SECRET:
        test_playit(address)


def _start_playit(wait: int = 10) -> None:
    """`wait`: the seconds before it starts again when it stops by itself."""
    global playit_proc
    try:
        BIN.mkdir(parents=True, exist_ok=True)
        exe = BIN / "playit-2"  # the same as AGENT_FILE in playit.py
        if not exe.exists() or is_old(exe):
            log("[manager] Downloading playit.gg agent...")
            try:
                download("https://github.com/playit-cloud/playit-agent/releases/latest/download/playit-linux-amd64", exe)
                exe.chmod(0o755)
            except OSError:
                if not exe.exists():
                    raise  # else the old one still works
        # playitd: the agent daemon (same as the official Docker image: playitd --secret=... --platform-docker).
        # Everybody on this machine can see how a program was started. So the key is in a file that only root can open.
        private = Path("/tmp/playit")
        private.mkdir(mode=0o700, exist_ok=True)
        (private / "key").write_text(PLAYIT_SECRET)
        p = subprocess.Popen([str(exe), f"--secret-path={private / 'key'}", "--platform-docker",
                              f"--cert-dir={BIN / 'playit-certs'}", f"--socket-path={private / 'socket'}"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        playit_proc = p
        hide = PLAYIT_SECRET
        not_needed = quiet.Quiet()

        def pump():
            for raw in iter(p.stdout.readline, b""):
                txt = raw.decode("utf-8", errors="replace").strip()
                if txt:
                    text = f"[playit] {ANSI_RE.sub('', txt).replace(hide, '***')[:300]}"
                    if not not_needed.hides(text):
                        log(text)
            time.sleep(wait)
            with playit_lock:
                if playit_proc is p and p.poll() is not None and not stop_requested.is_set():
                    log("[manager] The playit.gg agent stopped by itself. Starting it again.")
                    with user.as_root():
                        _start_playit(min(wait * 2, 600))

        threading.Thread(target=pump, daemon=True).start()
        log("[manager] playit.gg agent started.")
    except Exception as e:
        log(f"[manager] playit.gg agent failed: {e}")


def install_neoforge(java: str, jar: Path, build: str) -> Path:
    """NeoForge has an installer. It puts its files in the server folder; the result is a file with the Java options."""
    args = SRV / "libraries/net/neoforged/neoforge" / build / "unix_args.txt"
    done = SRV / ".mcg_neoforge"
    if not args.exists() or not done.exists() or done.read_text() != build:
        set_state(step="Installing NeoForge", progress=0.42)
        log(f"[manager] Installing NeoForge {build}...")
        r = subprocess.run([java, "-jar", str(jar), "--installServer"], cwd=SRV, capture_output=True, text=True, timeout=600)
        if r.returncode or not args.exists():
            raise RuntimeError(f"NeoForge could not be installed: {(r.stdout + r.stderr).strip()[-200:]}")
        done.write_text(build)
    return args


# ---- fast start. Paper and Vanilla are one file with a hundred others inside. At each start they check and open them all,
# and Java reads 30,000 classes. We unpack once, and let Java save the classes as it uses them ("CDS"; the newer "AOT
# cache" of Java 25 fails on a program as big as Paper). A machine of its own does that, once per version. Without these files a server starts as always.
# All goes in one .pack file: a hundred small files from the Volume one by one take longer than Minecraft itself.
FAST_KINDS = ("paper", "purpur", "folia", "vanilla")  # Fabric and NeoForge load classes their own way
FAST_RUN = Path(os.environ.get("MC_FAST_RUN", "/tmp/fast"))  # on the machine itself. Java wants the same place each time
PART = 4 << 20
fast_off = threading.Event()  # it did not start with them: go without
fast_used: list[Path] = []  # the pack that this start uses


def fast_pack(jar: Path, java: str) -> Path:
    m = re.search(r'JAVA_RUNTIME_VERSION="([^"]+)"', (Path(java).parent.parent / "release").read_text())
    return FAST / (re.sub(r"[^\w.-]", "_", f"{jar.stem}-java{m[1] if m else 0}") + ".pack")


def pack_write(pack: Path, home: Path, info: dict, names: list[str]) -> None:
    """[length of the index] [index] [parts of 4 MB, compressed when that helps]"""
    info["files"], parts, at = [], [], 0
    for name in names:
        f = home / name
        row = {"name": name, "size": f.stat().st_size, "time": int(f.stat().st_mtime), "parts": []}
        with f.open("rb") as src:
            while raw := src.read(PART):
                small = zlib.compress(raw, 1)
                small = small if len(small) < len(raw) * 0.9 else raw
                row["parts"].append([at, len(small), small is not raw])
                parts.append(small)
                at += len(small)
        info["files"].append(row)
    head = json.dumps(info).encode()
    tmp = pack.with_suffix(".part")
    with tmp.open("wb") as out:
        out.write(len(head).to_bytes(8, "big") + head)
        for p in parts:
            out.write(p)
    tmp.replace(pack)


def pack_read(pack: Path, home: Path) -> dict:
    """Unpacks it, many parts at once."""
    fd = os.open(pack, os.O_RDONLY)
    try:
        n = int.from_bytes(os.pread(fd, 8, 0), "big")
        head = os.pread(fd, n, 8)
        info = json.loads(head)

        def part(job: tuple) -> None:
            to, place, (at, size, small) = job
            raw = b""
            while len(raw) < size:
                more = os.pread(fd, size - len(raw), 8 + n + at + len(raw))
                if not more:
                    raise ValueError("the pack is too short")
                raw += more
            os.pwrite(to, zlib.decompress(raw) if small else raw, place)

        jobs, open_files = [], []
        for f in info["files"]:
            path = home / f["name"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.unlink(missing_ok=True)
            open_files.append(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644))
            jobs += [(open_files[-1], i * PART, p) for i, p in enumerate(f["parts"])]
        try:
            with ThreadPoolExecutor(32) as pool:
                list(pool.map(part, jobs))
        finally:
            for x in open_files:
                os.close(x)
        for f in info["files"]:
            os.utime(home / f["name"], (f["time"], f["time"]))  # Java checks size and time
        return info
    finally:
        os.close(fd)


def fast_command(jar: Path, java: str, version: str) -> list[str]:
    fast_used.clear()
    if KIND not in FAST_KINDS or fast_off.is_set():
        return []
    try:
        pack = fast_pack(jar, java)
        if pack.with_suffix(".no").exists():
            return []
        if not pack.exists():
            set_state(fast_need={"kind": KIND, "version": version, "key": pack.stem})
            return []
        t = time.time()
        home = FAST_RUN / pack.stem
        mark = home / "info.json"  # a restart on this machine has them already
        info = json.loads(mark.read_text()) if mark.exists() else pack_read(pack, home)
        mark.write_text(json.dumps(info))
        log(f"[manager] Fast start files loaded in {time.time() - t:.1f} s")
        pack.with_suffix(".used").touch()
        fast_used.append(pack)
        return [f"-XX:SharedArchiveFile={home / info['cache']}", "-cp", ":".join(str(home / f) for f in info["cp"]), info["main"]]
    except Exception as e:
        log(f"[manager] No fast start: {e}")
        if isinstance(e, (ValueError, zlib.error)):  # damaged: the next start has it made again
            pack.unlink(missing_ok=True)
        return []


def unsign(jar: Path) -> None:
    """Java does not keep classes from signed files. Takes the signature out of our own copy."""
    with zipfile.ZipFile(jar) as z:
        if not any(re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC)", n) for n in z.namelist()):
            return
        tmp = jar.with_suffix(".tmp")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as out:
            for item in z.infolist():
                if not re.fullmatch(r"META-INF/[^/]+\.(SF|RSA|DSA|EC)", item.filename):
                    out.writestr(item, z.read(item))
    tmp.replace(jar)


def fast_make() -> int:
    """Makes the pack, in a machine of its own. No world of yours is touched."""
    FAST.mkdir(parents=True, exist_ok=True)
    found = software.find(KIND, VERSION)
    jar = Path("/tmp") / found["file"]  # its own copy: the one on the Volume can be half there, a server saves it right now
    java = pick_java(found["java"])
    pack = fast_pack(jar, java)
    if pack.exists():
        return 0
    download(found["url"], jar)
    home = FAST_RUN / pack.stem
    home.mkdir(parents=True, exist_ok=True)

    def no(why: str) -> int:
        pack.with_suffix(".no").write_text(why)
        commit_volume()
        print("[fast]", pack.stem, why, flush=True)
        return 0

    subprocess.run([java, f"-DbundlerRepoDir={home}", "-Dpaperclip.patchonly=true", "-DbundlerMainClass=", "-jar", str(jar)],
                   cwd=home, timeout=200, check=False)
    with zipfile.ZipFile(jar) as z:
        names = z.namelist()
        if "META-INF/libraries.list" not in names or "META-INF/main-class" not in names:
            return no("an old kind of server file")
        main_class = z.read("META-INF/main-class").decode().strip()
        libs = ["libraries/" + ln.split("\t")[2] for ln in z.read("META-INF/libraries.list").decode().splitlines() if ln.strip()]
    game = [str(f.relative_to(home)) for f in (home / "versions").rglob("*.jar")]
    cp = game + [x for x in libs if (home / x).exists()]
    if len(game) != 1 or len(cp) <= len(libs) * 0.9:
        return no("unpacking gave other files")
    for f in cp:
        unsign(home / f)
        os.utime(home / f, (1_700_000_000, 1_700_000_000))

    # A short run in an empty world, to see which classes it uses.
    work = Path("/tmp/fast-world")
    work.mkdir(exist_ok=True)
    (work / "eula.txt").write_text("# Accepted via the dashboard (https://aka.ms/MinecraftEULA)\neula=true\n")
    (work / "server.properties").write_text("server-port=25599\nserver-ip=127.0.0.1\nview-distance=6\n")
    name = "app.jsa"
    p = subprocess.Popen([java, "-Xms2G", "-Xmx2G", *found["flags"], f"-XX:ArchiveClassesAtExit={home / name}",
                          "-cp", ":".join(str(home / f) for f in cp), main_class, "--nogui"],
                         cwd=work, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    late = threading.Timer(400, p.kill)
    late.start()
    failed, started = False, False
    for raw in iter(p.stdout.readline, b""):
        line = raw.decode("utf-8", errors="replace")
        failed = failed or "Child process failed" in line
        if "[warning]" not in line:
            print(line, end="", flush=True)
        if DONE_RE.search(line):
            started = True
            p.stdin.write(b"stop\n")
            p.stdin.flush()
    p.wait()
    late.cancel()
    if failed or not started or not (home / name).exists():
        return no("Java made no cache")
    pack_write(pack, home, {"main": main_class, "cp": cp, "cache": name}, [name, *cp])
    pack.with_suffix(".used").touch()
    for old in FAST.glob("*.used"):  # versions that no server used for a month
        if time.time() - old.stat().st_mtime > 30 * 86400:
            old.with_suffix(".pack").unlink(missing_ok=True)
            old.unlink()
    commit_volume()
    print("[fast]", pack.stem, "ready", pack.stat().st_size >> 20, "MB", flush=True)
    return 0


def safe_log() -> list[str]:
    """Old servers have a Log4j where a chat message can run code ("Log4Shell"). Not all builds of Paper are repaired. The
    part that does it is one class. Java looks here first, finds an empty one, and Log4j goes on without it."""
    if software.vtuple(str(state["version"])) >= (1, 18, 1):
        return []
    def text(t: str) -> bytes:
        return b"\x01" + len(t).to_bytes(2, "big") + t.encode()
    name = "org/apache/logging/log4j/core/lookup/JndiLookup"
    code = (bytes.fromhex("cafebabe000000340005" "070002") + text(name) + bytes.fromhex("070004") + text("java/lang/Object")
            + bytes.fromhex("0021" "0001" "0003" "0000000000000000"))
    jar = Path("/tmp/cubby-safe-log.jar")
    with zipfile.ZipFile(jar, "w") as z:
        z.writestr(f"{name}.class", code)
    return [f"-Xbootclasspath/a:{jar}"]


def check_download(program: Path, checksums: str) -> None:
    """Is it the file that the makers of Pumpkin published?"""
    if os.access(program, os.X_OK):
        return  # checked before
    with urllib.request.urlopen(urllib.request.Request(checksums, headers={"User-Agent": UA}), timeout=30) as r:
        right = re.search(r"(?m)^([0-9a-f]{64})\s+\*?pumpkin-X64-Linux$", r.read().decode())
    with program.open("rb") as f:
        if not right or hashlib.file_digest(f, "sha256").hexdigest() != right[1]:
            program.unlink()
            raise RuntimeError("The download of Pumpkin is damaged. Start again.")
    program.chmod(0o755)


def server_command() -> list[str]:
    """Downloads the server when it is not there yet, and gives the command that starts it."""
    global server_file
    name = software.KINDS[KIND]["name"]
    set_state(step=f"Finding {name}", progress=0.25)
    version = pick_version()
    found = software.find(KIND, version)
    build = found["build"]
    set_state(version=version, build=build)
    if not found["stable"]:
        log(f"[manager] Note: {name} {version} has no stable build yet; using test build {build}.")
    server_file = found["file"]
    jar = JARS / server_file
    if not jar.exists():
        set_state(step=f"Downloading {name} {version}", progress=0.3)
        log(f"[manager] Downloading {name} {version} build {build}...")
        download(found["url"], jar, lambda share: set_state(progress=0.3 + 0.12 * share))
    if IS_TERRARIA:
        set_state(step="Unpacking", progress=0.45)
        program = terraria.prepare(KIND, jar, JARS, download)
        if KIND == "tmodloader":
            user.give(terraria.PROGRAM)  # it writes its log there
            tmodloader.get_mods(SRV / "mods", MODS, version, JARS, download, log,
                                lambda mod, part: set_state(step=f"Downloading {mod}", progress=0.45 + 0.05 * part))
        (SRV / ".mcg_version").write_text(version)
        log(f"[manager] Starting {name} {build}" + ("" if build == version else f" for Terraria {version}"))
        return terraria.command(KIND, program, SRV)
    if IS_BEDROCK:
        set_state(step="Unpacking", progress=0.45)
        program = bedrock.prepare(jar, SRV, user.give)
        (SRV / ".mcg_version").write_text(version)
        log(f"[manager] Starting Minecraft Bedrock {version}")
        return bedrock.command(program)
    if IS_PUMPKIN:
        check_download(jar, found["checksums"])
        (SRV / ".mcg_version").write_text(version)
        log(f"[manager] Starting {name} {build} for Minecraft {version}")
        return [str(jar)]
    java = pick_java(found["java"])
    run = fast_command(jar, java, version) or ["-jar", str(jar)]
    if KIND == "neoforge":
        run = [f"@{install_neoforge(java, jar, build).relative_to(SRV)}"]
    (SRV / ".mcg_version").write_text(version)
    (SRV / "eula.txt").write_text("# Accepted via the dashboard (https://aka.ms/MinecraftEULA)\neula=true\n")
    heap = max(512, RAM_MB)
    log(f"[manager] Starting {name} {version} #{build} with {Path(java).parent.parent.name} java, {heap} MB heap")
    old = software.vtuple(str(state["version"])) < (1, 15)  # does not know that word, and never opens a window here
    # On a big machine Paper makes new land with more threads. All that land and its monsters come to the one thread that
    # runs the world: with 30 players a tick took 70 ms, and with one thread for new land 18 ms.
    land = [f"-D{brand}.WorkerThreadCount=1" for brand in ("Paper", "Purpur", "Folia")] if KIND in ("paper", "purpur", "folia") else []
    return [java, f"-Xms{heap}M", f"-Xmx{heap}M", *land, *found["flags"], *safe_log(), *run, *([] if old else ["--nogui"])]


# From Minecraft 26 on, Paper keeps these per world. The others keep them once, for all worlds.
ONCE = ("world_gen_settings.dat", "game_rules.dat", "weather.dat", "scheduled_events.dat")


def other_kind() -> None:
    """The first start as another kind: a backup of the world first, because blocks of mods can disappear."""
    mark = SRV / ".mcg_kind"
    last = mark.read_text().strip() if mark.exists() else WAS
    changed = bool(last) and last != KIND and (SRV / "world" / "level.dat").exists()
    if changed:
        log(f"[manager] This server was {software.KINDS.get(last, {}).get('name', last)} and is now {software.KINDS[KIND]['name']}. Making a backup first.")
        software.find(KIND, pick_version())  # stops here when this kind has no such version
        set_state(step="Backing up the world", progress=0.2)
        backup(f"before-{KIND}")
    if software.KINDS[KIND]["folder"] != "plugins":  # also without a change: the world can be an import or a backup from Paper
        from_paper = changed and software.KINDS.get(last, {}).get("folder") == "plugins"
        for name in ONCE:
            old, new = (SRV / "world" / x / "data" / "minecraft" / name for x in ("dimensions/minecraft/overworld", "."))
            if old.exists() and (from_paper or not new.exists()):
                new.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(old, new)
        for folder, dim in (("world_nether", "DIM-1"), ("world_the_end", "DIM1")):  # before 26: folders of their own
            old, new = SRV / folder / dim, SRV / "world" / dim
            if (old / "region").is_dir() and not (new / "region").exists():
                shutil.rmtree(new, ignore_errors=True)
                shutil.move(old, new)
                shutil.rmtree(SRV / folder)  # Paper moves the world back by itself, but only when this is gone
    elif changed and software.KINDS.get(last, {}).get("folder") != "plugins":  # back to Paper: with the rules of now
        for name in ONCE[1:3]:
            now = SRV / "world" / "data" / "minecraft" / name
            for old in (SRV / "world" / "dimensions" / "minecraft").glob(f"*/data/minecraft/{name}") if now.exists() else []:
                shutil.copyfile(now, old)
    mark.write_text(KIND)


def start_game(command: list[str], more: dict) -> subprocess.Popen:
    added = extras.of(command, SRV, OWN)
    set_state(extras=added)
    try:
        extras.save(added, SRV)
    except OSError as e:
        log(f"[manager] {e}")
    user.give(SRV)
    options = user.options()
    options["env"] |= {**terraria.environment(KIND, SRV), **more}
    game = subprocess.Popen(command, cwd=SRV, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **options)
    user.share_rights(True)
    return game


def wait_for_end() -> int:
    code = proc.wait()
    gate.stop()
    user.share_rights(False)
    user.end_all()
    user.give(SRV)  # a plugin can leave a link to another server
    return code


def read_log() -> None:
    (terraria_reader if IS_TERRARIA else bedrock_reader if IS_BEDROCK else reader)()


def main() -> int:
    global proc
    saved_log.start()
    server = ThreadingHTTPServer(("0.0.0.0", 8080), Api)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    signal.signal(signal.SIGTERM, lambda *_: request_stop())
    signal.signal(signal.SIGUSR1, lambda *_: threading.Thread(target=interrupt, daemon=True).start())
    if RESUMED:
        log("[manager] Modal moved this server to another machine. This was not a crash. "
            + ("The world was saved." if RESUMED == "saved" else "The last minutes may be lost."))

    try:
        SRV.mkdir(parents=True, exist_ok=True)
        JARS.mkdir(parents=True, exist_ok=True)
        user.prepare()
        other_kind()
        base = server_command()
        write_properties()
        if stop_requested.is_set():
            log(f"[manager] Stopped before {GAME} started.")
            commit_volume()
            set_state(status="stopped", step="Stopped")
            time.sleep(3)  # last state read
            return 0
        cmd, more = full_command(base)
        delete_old_programs(cmd)
        if not stop_requested.is_set():
            set_state(status="starting", step=f"Starting {GAME}", progress=0.5)
        proc = start_game(cmd, more)
        if stop_requested.is_set():  # pressed just now, before proc was set
            threading.Thread(target=_stop, daemon=True).start()
    except Exception as e:
        log(f"[manager] Start failed: {e}")
        set_state(status="error", step="Start failed", error=str(e)[:300])
        saved_log.finish(went_wrong=True)
        commit_volume()
        time.sleep(20)  # let the dashboard read the error
        return 1

    start_playit()
    threading.Thread(target=read_log, daemon=True).start()
    threading.Thread(target=idle_watch, daemon=True).start()
    threading.Thread(target=backup_watch, daemon=True).start()
    threading.Thread(target=usage_watch, args=(proc.pid,), daemon=True).start()
    rc = wait_for_end()

    def once_more() -> bool:
        """It ended before it was ready. When the fast start did that, the normal way still works."""
        if not fast_used or fast_off.is_set() or ready.is_set() or stop_requested.is_set():
            return False
        log("[manager] The fast start did not work. Starting the normal way.")
        fast_off.set()
        set_state(status="starting")
        return True

    while (restarting.is_set() or once_more()) and not stop_requested.is_set():
        tried = fast_used[0] if fast_used and fast_off.is_set() else None
        try:
            try:
                base = server_command()
            except Exception as e:  # for example an older version than the world: go on with the one it had
                log(f"[manager] {e}")
                set_state(address_problem=str(e)[:300])
            write_properties()
            cmd, more = full_command(base, again=True)
            set_state(step=f"Starting {GAME}", progress=0.5)
            proc = start_game(cmd, more)
        except Exception as e:
            log(f"[manager] Restart failed: {e}")
            break
        restarting.clear()
        if stop_requested.is_set():
            threading.Thread(target=_stop, daemon=True).start()
        threading.Thread(target=read_log, daemon=True).start()
        threading.Thread(target=usage_watch, args=(proc.pid,), daemon=True).start()
        rc = wait_for_end()
        if tried and ready.is_set():  # so it was the fast start, and not a plugin or the world
            tried.with_suffix(".no").write_text("it did not start with it")
    gate.stop()
    log(f"[manager] Server exited with code {rc}.")
    saved_log.finish(went_wrong=rc != 0 and not stop_requested.is_set())
    set_state(status="stopping", step="Saving to volume", progress=0.8)
    commit_volume()
    set_state(status="stopped", step="Stopped")
    if not interrupted.is_set():
        time.sleep(3)  # last state read
    return 0 if rc == 0 or stop_requested.is_set() else rc


if __name__ == "__main__":
    sys.exit(fast_make() if os.environ.get("MC_MAKE") else main())
