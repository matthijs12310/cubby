"""Minecraft server supervisor. Runs inside the Modal Function or Sandbox of one server.

- Downloads the Paper jar for MC_VERSION (cached on the Volume) and picks a matching Java.
- Runs the server, keeps the console log, accepts console commands.
- Small HTTP API on :8080 (Bearer MC_TOKEN) for the dashboard: state, log, command, stop, backup.
- Stops itself after MC_IDLE_MIN minutes with no players, then commits the Volume.
- SIGUSR1 = Modal interrupts this machine: warns players, saves and stops within ~20 s.
- Optional playit.gg agent (PLAYIT_SECRET) for a fixed join address.
- MC_ADDRESS=minekube: loads the Minekube Connect plugin, a fixed address without an account.

Standard library only.
"""

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

DATA = Path(os.environ.get("MC_DATA", "/data"))
SID = os.environ["MC_ID"]
SRV = DATA / "servers" / SID
JARS = DATA / "jars"
BIN = DATA / "bin"
TOKEN = os.environ["MC_TOKEN"]
VERSION = os.environ.get("MC_VERSION", "latest")
RAM_MB = int(os.environ.get("MC_RAM_MB", "2048"))
IDLE_MIN = float(os.environ.get("MC_IDLE_MIN", "10"))
PROPS = json.loads(os.environ.get("MC_PROPS", "{}") or "{}")
PLAYIT_SECRET = os.environ.get("PLAYIT_SECRET", "").strip()
DEADLINE = float(os.environ.get("MC_DEADLINE", "0") or 0)  # end of "max run time" (epoch), 0 = none
ADDRESS = os.environ.get("MC_ADDRESS", "modal")
RESUMED = os.environ.get("MC_RESUMED", "")  # "saved"/"unsaved" when Modal started this server again
BOOT_ID = f"{time.time():.0f}-{os.getpid()}"
CONNECT_REPO = "https://github.com/minekube/connect-java/releases"
PAPER_API = "https://fill.papermc.io/v3/projects/paper"
UA = "modal-cloud-gaming (minecraft manager)"
JAVA_DIRS = {25: "/opt/java/25", 21: "/opt/java/21", 17: "/opt/java/17"}
WORLD_DIRS = ("world", "world_nether", "world_the_end")

lock = threading.Lock()
log_lines: list[tuple[int, str]] = []
log_seq = 0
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
    "error": None,
    "backup": None,
    "stop_at": None,  # when Stop was pressed, and after how many seconds the server is ended by force
    "stop_limit": None,
    "killed": False,
    "address_problem": None,
}
proc: subprocess.Popen | None = None
stop_requested = threading.Event()
ready = threading.Event()  # Minecraft finished loading
interrupted = threading.Event()  # by Modal: every second counts


ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def log(line: str) -> None:
    global log_seq
    line = ANSI_RE.sub("", line).rstrip("\r\n")
    with lock:
        log_seq += 1
        log_lines.append((log_seq, line))
        if len(log_lines) > 3000:
            del log_lines[:500]
    print(line, flush=True)


def set_state(**kw) -> None:
    with lock:
        state.update(kw)


def http_json(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def download(url: str, dest: Path) -> None:
    tmp = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        shutil.copyfileobj(r, f, 1 << 20)
    tmp.replace(dest)


def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4])


def last_version() -> str | None:
    f = SRV / ".mcg_version"
    return f.read_text().strip() or None if f.exists() else None


def resolve_paper() -> tuple[str, int, str, int, list[str]]:
    """Returns (version, build, jar_url, java_min, recommended_flags)."""
    version = VERSION
    builds = None
    last = last_version()
    if version in ("", "latest") and last:
        # Never move an existing world to an older version (Minecraft can't open it).
        groups = http_json(PAPER_API)["versions"]
        newer = [v for g in groups.values() for v in g if re.fullmatch(r"[0-9.]+", v) and vtuple(v) >= vtuple(last)]
        stable_newer = []
        for v in newer[:8]:
            bl = http_json(f"{PAPER_API}/versions/{v}/builds")
            if any(b.get("channel") == "STABLE" for b in bl):
                stable_newer.append((v, bl))
                break
        version, builds = stable_newer[0] if stable_newer else (last, None)
    elif version not in ("", "latest") and last and vtuple(version) < vtuple(last):
        raise RuntimeError(f"This world was last opened with Minecraft {last}. "
                           f"Pick {last} or newer (an older version can't open it).")
    if version in ("", "latest"):
        groups = http_json(PAPER_API)["versions"]
        candidates = [v for g in groups.values() for v in g if re.fullmatch(r"[0-9.]+", v)]
        # "latest" = newest release that already has a STABLE Paper build (new versions start as alpha/beta).
        for v in candidates[:8]:
            bl = http_json(f"{PAPER_API}/versions/{v}/builds")
            if any(b.get("channel") == "STABLE" for b in bl):
                version, builds = v, bl
                break
        else:
            version = candidates[0] if candidates else next(iter(groups.values()))[0]
    info = http_json(f"{PAPER_API}/versions/{version}")["version"]
    if builds is None:
        builds = http_json(f"{PAPER_API}/versions/{version}/builds")
    stable = [b for b in builds if b.get("channel") == "STABLE"]
    b = (stable or builds)[0]
    if not stable:
        log(f"[manager] Note: Paper {version} has no stable build yet; using {b.get('channel', '?').lower()} build {b['id']}.")
    dl = b["downloads"]["server:default"]
    java_min = int(((info.get("java") or {}).get("version") or {}).get("minimum") or 21)
    flags = ((info.get("java") or {}).get("flags") or {}).get("recommended") or []
    return version, int(b["id"]), dl["url"], java_min, flags


def pick_java(minimum: int) -> str:
    for v in sorted(JAVA_DIRS):
        if v >= minimum and Path(JAVA_DIRS[v], "bin", "java").exists():
            return str(Path(JAVA_DIRS[v], "bin", "java"))
    best = max(JAVA_DIRS)
    return str(Path(JAVA_DIRS[best], "bin", "java"))


def write_properties() -> None:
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


def commit_volume() -> None:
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
LIST_RE = re.compile(r"There are (\d+) of a max of (\d+) players online:?\s*(.*)$")
DONE_RE = re.compile(r"\]: Done \(([0-9.]+)s\)!")


def reader() -> None:
    assert proc and proc.stdout
    for raw in iter(proc.stdout.readline, b""):
        line = raw.decode("utf-8", errors="replace")
        log(line)
        if m := DONE_RE.search(line):
            ready.set()
            if not stop_requested.is_set():  # a stop during the start stays "stopping"
                set_state(status="running", step="Running", ready_at=time.time(), last_player_at=time.time())
        elif "[connect]" in line and (m := re.search("rejected the endpoint token|invalid endpoint name", line)):
            why = "is not allowed" if "invalid" in m[0] else "belongs to someone else"
            set_state(address_problem=f"This Minekube name {why}. Pick another name in the settings, "
                                      "then restart the server. Until then, use the address shown here.")
        elif m := JOIN_RE.search(line):
            with lock:
                if m.group(1) not in state["players"]:
                    state["players"].append(m.group(1))
                state["last_player_at"] = time.time()
        elif m := LEFT_RE.search(line):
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


def idle_watch() -> None:
    while not stop_requested.is_set():
        time.sleep(30)
        with lock:
            running = state["status"] == "running"
            players = len(state["players"])
            idle_for = time.time() - state["last_player_at"]
        if running and DEADLINE and time.time() > DEADLINE:
            log("[manager] Max run time reached. Saving and stopping.")
            send("say The max run time is reached. The server saves the world and stops.")
            time.sleep(5)
            request_stop()
            return
        if running:
            send("list")  # keeps the player list exact
            if players == 0 and IDLE_MIN > 0 and idle_for > IDLE_MIN * 60:
                log(f"[manager] No players for {IDLE_MIN:g} min. Stopping to save credit.")
                request_stop()
                return


def request_stop() -> None:
    if stop_requested.is_set():
        return
    stop_requested.set()
    set_state(status="stopping", step="Saving world and stopping")
    threading.Thread(target=_stop, daemon=True).start()


def interrupt() -> None:
    """Modal needs this machine: we have ~30 s. Modal then starts the server again elsewhere."""
    if stop_requested.is_set():
        return  # already saving and stopping
    stop_requested.set()
    interrupted.set()
    with lock:
        players = len(state["players"])
    set_state(status="stopping", step="Modal needs this machine. Saving the world")
    log("[manager] Modal interrupts this machine (not a crash). Saving the world; the server starts again by itself.")
    if not proc:
        commit_volume()
        os._exit(1)
    if ready.is_set():
        where = "the same address" if ADDRESS in ("playit", "minekube") else "the new address from the dashboard"
        if players:
            send('title @a title {"text":"Server is moving","color":"yellow"}')
            send(f"say This server moves to another machine. The world is saved. Join again in 1-2 minutes with {where}.")
        send("save-all flush")
        if players:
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
                send("stop")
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
    set_state(backup="running")
    try:
        if running:
            send("save-off")
            send("save-all flush")
            time.sleep(4)
        bdir = SRV / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y-%m-%d_%H-%M-%S") + (f"_{label}" if label else "") + ".zip"
        tmp = bdir / (name + ".part")
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as z:
            for d in WORLD_DIRS:
                base = SRV / d
                if not base.exists():
                    continue
                for f in base.rglob("*"):
                    if f.is_file() and f.name != "session.lock":
                        z.write(f, f.relative_to(SRV))
        tmp.replace(bdir / name)
        log(f"[manager] Backup saved: {name}")
        return name
    finally:
        if running:
            send("save-on")
        set_state(backup=None)
        commit_volume()


PLAYER_RE = re.compile(r"[A-Za-z0-9_.]{1,20}")
PLAYER_CMDS = {
    "op": "op {}", "deop": "deop {}", "kick": "kick {}", "ban": "ban {}", "unban": "pardon {}",
    "whitelist-add": "whitelist add {}", "whitelist-remove": "whitelist remove {}",
    "whitelist-on": "whitelist on", "whitelist-off": "whitelist off",
}


def player_lists() -> dict:
    """Names in Minecraft's own files (the server writes them right after a command)."""
    out = {}
    for key, name in (("ops", "ops.json"), ("whitelist", "whitelist.json"), ("banned", "banned-players.json")):
        try:
            out[key] = [str(e.get("name")) for e in json.loads((SRV / name).read_text(encoding="utf-8")) if e.get("name")]
        except Exception:
            out[key] = []
    try:
        out["whitelist_on"] = "white-list=true" in (SRV / "server.properties").read_text(encoding="utf-8").splitlines()
    except Exception:
        out["whitelist_on"] = False
    return out


def player_action(action: str, name: str) -> tuple[bool, str]:
    """Runs one command and returns what the server answered."""
    if action not in PLAYER_CMDS:
        return False, "Unknown action"
    if "{}" in PLAYER_CMDS[action] and not PLAYER_RE.fullmatch(name):
        return False, "This is not a valid player name"
    if not ready.is_set() or stop_requested.is_set():
        return False, "The server is not ready"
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
            m = re.search(r"\]: (?:System chat: )?(.+)$", t)
            if m and not LIST_RE.search(t) and re.search(re.escape(name) if name else "whitelist", t, re.I) or m and re.search(
                    r"does not exist|Nothing changed|already|not banned|not whitelisted|No player was found|error occurred", t):
                bad = re.search(r"does not exist|No player was found|error occurred", t)
                return not bad, m.group(1)[:200]
    return True, "Sent. See the console for the answer."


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
            return self._json(s)
        if self.path == "/api/players":
            with lock:
                online = list(state["players"])
            return self._json({"ok": True, "online": online, **player_lists()})
        if self.path.startswith("/api/log"):
            m = re.search(r"since=(\d+)", self.path)
            since = int(m.group(1)) if m else 0
            with lock:
                lines = [(n, t) for n, t in log_lines if n > since][-1000:]
                last = log_seq
            return self._json({"seq": last, "lines": lines, "boot": BOOT_ID})
        self._json({"ok": False, "error": "not found"}, 404)

    def do_POST(self):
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
            threading.Thread(target=start_playit, args=(secret,), daemon=True).start()
            return self._json({"ok": True})
        if self.path == "/api/stop":
            request_stop()
            return self._json({"ok": True})
        if self.path == "/api/backup":
            if state["backup"]:
                return self._json({"ok": False, "error": "backup already running"}, 409)
            threading.Thread(target=backup, args=(str(body.get("label") or "")[:30],), daemon=True).start()
            return self._json({"ok": True})
        self._json({"ok": False, "error": "not found"}, 404)


playit_proc = None
playit_lock = threading.Lock()


def start_playit(secret: str | None = None) -> None:
    """Starts the agent; with a new secret, the old agent stops first ("" only stops it)."""
    global PLAYIT_SECRET, ADDRESS, playit_proc
    with playit_lock:
        if secret is not None:
            if secret == PLAYIT_SECRET and playit_proc and playit_proc.poll() is None:
                return
            if playit_proc and playit_proc.poll() is None:
                playit_proc.terminate()
                log("[manager] playit.gg agent stopped.")
            playit_proc = None
            PLAYIT_SECRET, ADDRESS = secret, ("playit" if secret else "modal")
        if PLAYIT_SECRET:
            _start_playit()


def _start_playit() -> None:
    global playit_proc
    try:
        BIN.mkdir(parents=True, exist_ok=True)
        exe = BIN / "playit"
        if not exe.exists():
            log("[manager] Downloading playit.gg agent...")
            download("https://github.com/playit-cloud/playit-agent/releases/latest/download/playit-linux-amd64", exe)
            exe.chmod(0o755)
        # playitd: the agent daemon (same as the official Docker image: playitd --secret=... --platform-docker).
        p = subprocess.Popen([str(exe), f"--secret={PLAYIT_SECRET}", "--platform-docker",
                              f"--cert-dir={BIN / 'playit-certs'}", "--socket-path=/tmp/playitd.sock"],
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        playit_proc = p
        hide = PLAYIT_SECRET

        def pump():
            for raw in iter(p.stdout.readline, b""):
                txt = raw.decode("utf-8", errors="replace").strip()
                if txt:
                    log(f"[playit] {ANSI_RE.sub('', txt).replace(hide, '***')[:300]}")

        threading.Thread(target=pump, daemon=True).start()
        log("[manager] playit.gg agent started.")
    except Exception as e:
        log(f"[manager] playit.gg agent failed: {e}")


def main() -> int:
    global proc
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
        set_state(step="Finding Paper build")
        version, build, url, java_min, flags = resolve_paper()
        set_state(version=version, build=build)
        jar = JARS / f"paper-{version}-{build}.jar"
        if not jar.exists():
            set_state(step=f"Downloading Paper {version} #{build}")
            log(f"[manager] Downloading Paper {version} build {build}...")
            download(url, jar)
        (SRV / ".mcg_version").write_text(version)
        (SRV / "eula.txt").write_text("# Accepted via the dashboard (https://aka.ms/MinecraftEULA)\neula=true\n")
        write_properties()
        if stop_requested.is_set():
            log("[manager] Stopped before Minecraft started.")
            commit_volume()
            set_state(status="stopped", step="Stopped")
            time.sleep(3)  # last state read
            return 0
        java = pick_java(java_min)
        heap = max(512, RAM_MB)
        cmd = [java, f"-Xms{heap}M", f"-Xmx{heap}M", *flags, "-jar", str(jar), "--nogui"]
        if ADDRESS == "minekube":
            cmd.append(f"--add-plugin={minekube_plugin()}")
        log(f"[manager] Starting Paper {version} #{build} with {Path(java).parent.parent.name} java, {heap} MB heap")
        if not stop_requested.is_set():
            set_state(status="starting", step="Starting server")
        proc = subprocess.Popen(cmd, cwd=SRV, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        if stop_requested.is_set():  # pressed just now, before proc was set
            threading.Thread(target=_stop, daemon=True).start()
    except Exception as e:
        log(f"[manager] Start failed: {e}")
        set_state(status="error", step="Start failed", error=str(e)[:300])
        time.sleep(20)  # let the dashboard read the error
        return 1

    start_playit()
    threading.Thread(target=reader, daemon=True).start()
    threading.Thread(target=idle_watch, daemon=True).start()
    rc = proc.wait()
    log(f"[manager] Server exited with code {rc}.")
    set_state(status="stopping", step="Saving to volume")
    commit_volume()
    set_state(status="stopped", step="Stopped")
    if not interrupted.is_set():
        time.sleep(3)  # last state read
    return 0 if rc == 0 or stop_requested.is_set() else rc


if __name__ == "__main__":
    sys.exit(main())
