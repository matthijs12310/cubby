"""Minekube without its plugin: their proxy "Gate" takes the port of the server, checks the accounts of the players and
passes them on to Minecraft, which then only listens on this machine itself. For the kinds and versions that the plugin
can't do. The supervisor uses it (mc_host.supervisor_code() sends this file along). Standard library only.
"""

import base64
import json
import os
import re
import secrets
import socket
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

import pumpkin

RELEASES = "https://github.com/minekube/gate/releases"
MODRINTH = "https://api.modrinth.com/v2/project"
FABRIC_MODS = {"fabricproxy-lite": "fabricproxy-lite", "fabric-api": "fabric-api"}  # mod id -> project on Modrinth
ADD_MODS = "-Dfabric.addMods="
PORT = 25565
SERVER_PORT = 25566
# In its log. The name comes from the account, so a player can't write this line.
NOT_ALLOWED_RE = re.compile(r'\tplayer disconnected from server while connecting\t\{"name": "([A-Za-z0-9_.]{1,20})", "id": "([0-9a-f-]{36})", '
                            r'"server": "cubby", "reason": "[^"]*(?:not_whitelisted|not white-?listed)', re.I)
MARK = ".cubby-gate"  # the settings of this server are made for Gate now


class NotPossible(Exception):
    """Gate can't do this server. The text is for the owner."""


def _set_line(path: Path, name: str, value: str) -> None:
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith(f"{name}=")]
    path.write_text("\n".join([*lines, f"{name}={value}"]) + "\n", encoding="utf-8")


def _paper_settings(server: Path, secret: str) -> None:
    """Paper trusts who Gate sends, when it knows the secret. Without a secret it trusts nobody again."""
    path = server / "config" / "paper-global.yml"
    values = {"enabled": str(bool(secret)).lower(), "online-mode": "true", "secret": f"'{secret}'"}
    block = "  velocity:\n" + "".join(f"    {name}: {value}\n" for name, value in values.items())
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if re.search(r"(?m)^  velocity:", text):
        text = re.sub(r"(?m)^  velocity:.*\n(?:    .*\n?)*", lambda _: block, text, count=1)
    elif re.search(r"(?m)^proxies:", text):
        text = re.sub(r"(?m)^proxies:.*\n", lambda _: "proxies:\n" + block, text, count=1)
    elif secret:
        text += "proxies:\n" + block
    else:
        return
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")


def undo(server: Path) -> None:
    """Back to a server that players reach directly. It must check the accounts itself again."""
    mark = server / MARK
    if not mark.exists():
        return
    _set_line(server / "server.properties", "server-ip", "")
    _set_line(server / "server.properties", "online-mode", "true")  # your own setting is written after this
    _paper_settings(server, "")
    mark.unlink()


def save_key(server: Path, key: str, has_plugin: bool) -> None:
    """The name belongs to this key. Gate and the plugin each read it from their own file."""
    for path in (server / ".gate" / "connect.json", *([server / "plugins" / "connect" / "token.json"] if has_plugin else [])):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.unlink(missing_ok=True)  # it could be a link that a plugin made
        path.write_text(json.dumps({"token": key}), encoding="utf-8")


def with_mods(command: list[str], jars: list[Path]) -> list[str]:
    """Fabric loads these too, from outside the mods folder. It takes one list, and not the same mod twice."""
    old = next((option for option in command if option.startswith(ADD_MODS)), "")
    mods = old.removeprefix(ADD_MODS).split(os.pathsep) if old else []
    if any(Path(mod).name == "fabric-api.jar" for mod in mods):
        jars = [jar for jar in jars if "-fabric-api-" not in jar.name]
    option = ADD_MODS + os.pathsep.join([*mods, *map(str, jars)])
    return [command[0], option, *(one for one in command[1:] if one != old)]


class Gate:
    """One running Gate. `log`, `download` and `get_json` are those of the supervisor."""

    def __init__(self, tools: Path, log, download, get_json, user):
        self.tools, self.log, self.download, self.get_json, self.user = tools, log, download, get_json, user
        self.process: subprocess.Popen | None = None
        self.lock = threading.Lock()
        self.on_refused = lambda: None  # the name belongs to someone else
        self.on_not_allowed = lambda name, uuid: None  # a player who is not on the whitelist

    # ---- start and stop

    def start(self, server: Path, kind: str, version: str, name: str, props: dict) -> tuple[list[str], dict]:
        """Gives what the command of the server needs: Java options, and environment variables."""
        program = self._program()
        folder = server / ".gate"
        folder.mkdir(exist_ok=True)
        # The name belongs to this secret. The plugin keeps it in its own file, so both can use the name.
        token, of_plugin = folder / "connect.json", server / "plugins" / "connect" / "token.json"
        if of_plugin.exists():
            token.write_bytes(of_plugin.read_bytes())
        secret = secrets.token_urlsafe(24)
        (folder / "config.yml").write_text(json.dumps(self._settings(server, name, props, secret)), encoding="utf-8")  # JSON is YAML too
        self.user.give(folder)
        self._run(program, folder)
        try:
            newest = self._newest_minecraft()
            if _numbers(version) > _numbers(newest):
                raise NotPossible(f"Minekube works up to Minecraft {newest} now.")
            options = [ADD_MODS + self._mods(server, version)] if kind == "fabric" else []
        except BaseException:
            self.stop()
            raise
        if token.exists() and (server / "plugins").is_dir():
            of_plugin.parent.mkdir(exist_ok=True)
            of_plugin.write_bytes(token.read_bytes())

        if kind == "pumpkin":
            pumpkin.behind_proxy(server, SERVER_PORT, secret)
            self.log("[manager] Minekube runs in front of the server.")
            return options, {}
        (server / MARK).touch()  # first: undo() must know it, also when this machine stops right here
        properties = server / "server.properties"
        _set_line(properties, "server-port", str(SERVER_PORT))
        _set_line(properties, "server-ip", "127.0.0.1")
        _set_line(properties, "online-mode", "false")  # Gate checks the accounts, and nobody else can reach the server
        if kind != "fabric":
            _paper_settings(server, secret)
        self.log("[manager] Minekube runs in front of the server.")
        return options, {"FABRIC_PROXY_SECRET": secret} if kind == "fabric" else {}

    def _run(self, program: Path, folder: Path, wait: int = 5) -> None:
        """`wait`: the seconds before it starts again when it stops by itself."""
        self.process = process = subprocess.Popen(
            [str(program), "--config", "config.yml"], cwd=folder, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, **self.user.options())

        def watch():
            self._read(process)
            time.sleep(wait)
            with self.lock:
                if self.process is process:  # stop() did not do it
                    self.log("[manager] Minekube stopped by itself. Starting it again.")
                    self._run(program, folder, min(wait * 2, 600))

        threading.Thread(target=watch, daemon=True).start()

    def stop(self) -> None:
        with self.lock:
            process, self.process = self.process, None
        if process and process.poll() is None:
            process.terminate()
            try:
                process.wait(8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

    def _read(self, process: subprocess.Popen) -> None:
        for raw in iter(process.stdout.readline, b""):
            line = raw.decode("utf-8", errors="replace")
            if "401 Unauthorized" in line and self.process is process:
                self.on_refused()
            elif found := NOT_ALLOWED_RE.search(line):
                self.on_not_allowed(found[1], found[2])

    # ---- what it needs

    def _program(self) -> Path:
        """The newest version. Without internet: the one that is there."""
        try:
            with urllib.request.urlopen(f"{RELEASES}/latest", timeout=20) as answer:  # the API of GitHub has a low limit
                tag = answer.url.rsplit("/", 1)[-1]
            if not re.fullmatch(r"v[0-9.]+", tag):
                raise ValueError(f"unknown version {tag[:30]}")
            program = self.tools / f"gate-{tag[1:]}"
            if not program.exists():
                self.log(f"[manager] Downloading Minekube Gate {tag}...")
                self.download(f"{RELEASES}/download/{tag}/gate_{tag[1:]}_linux_amd64", program)
                program.chmod(0o755)
                for old in self.tools.glob("gate-*"):
                    if old != program and not old.name.endswith(".part"):
                        old.unlink(missing_ok=True)
            return program
        except Exception as error:
            there = sorted(self.tools.glob("gate-*[0-9]"), key=lambda path: _numbers(path.name))
            if not there:
                raise NotPossible("Minekube could not be downloaded.") from error
            return there[-1]

    def _mods(self, server: Path, version: str) -> str:
        """The mod that takes over the players of Gate. Fabric loads it from outside the mods folder."""
        folder = self.tools / "gate-mods" / version
        folder.mkdir(parents=True, exist_ok=True)
        use = []
        for mod, project in FABRIC_MODS.items():
            if mod == "fabric-api" and any((server / "mods").glob("fabric-api*.jar")):
                continue  # your own one
            jar = folder / f"{mod}.jar"
            if not jar.exists():
                found = self.get_json(f"{MODRINTH}/{project}/version?loaders=%5B%22fabric%22%5D&game_versions=%5B%22{version}%22%5D")
                if not found:
                    raise NotPossible(f"Minekube does not work with Fabric on Minecraft {version} yet.")
                files = found[0]["files"]
                self.download(next((file for file in files if file.get("primary")), files[0])["url"], jar)
            use.append(str(jar))
        return ":".join(use)

    @staticmethod
    def _settings(server: Path, name: str, props: dict, secret: str) -> dict:
        checks_accounts = bool(props.get("online-mode", True))
        status = {"motd": str(props.get("motd") or "A Cubby server"), "showMaxPlayers": int(props.get("max-players") or 20),
                  "logPingRequests": False}
        icon = server / "server-icon.png"
        if icon.exists():
            status["favicon"] = "data:image/png;base64," + base64.b64encode(icon.read_bytes()).decode()
        no_limit = {"enabled": False}  # through Minekube all players can have the same address
        return {
            "config": {
                "bind": f"0.0.0.0:{PORT}",
                "onlineMode": checks_accounts,
                "forceKeyAuthentication": False,
                "acceptTransfers": bool(props.get("accepts-transfers")),
                "builtinCommands": False,
                "brandSuffix": "",
                "failoverOnUnexpectedServerDisconnect": False,
                "servers": {"cubby": f"127.0.0.1:{SERVER_PORT}"},
                "try": ["cubby"],
                "forwarding": {"mode": "velocity", "velocitySecret": secret},
                "status": status,
                "quota": {"connections": no_limit, "logins": no_limit},
            },
            "connect": {"enabled": True, "name": name, "allowOfflineModePlayers": not checks_accounts},
        }

    def _newest_minecraft(self) -> str:
        """Gate names the versions it knows in the server list, like "Gate 1.7.2-1.7.5-26.4"."""
        hello = b"\x00\x00\x09127.0.0.1" + PORT.to_bytes(2, "big") + b"\x01"
        end = time.time() + 15
        while time.time() < end and self.process and self.process.poll() is None:
            try:
                with socket.create_connection(("127.0.0.1", PORT), timeout=3) as connection:
                    connection.sendall(bytes([len(hello)]) + hello + b"\x01\x00")
                    answer = b""
                    while part := connection.recv(65536):
                        answer += part
                        if found := re.search(rb'"version":\{[^}]*"name":"([^"]*)"', answer):
                            return found[1].decode().rsplit("-", 1)[-1]
            except OSError:
                pass
            time.sleep(0.2)
        raise NotPossible("Minekube did not start.")


def _numbers(version: str) -> tuple:
    return tuple(int(number) for number in re.findall(r"\d+", version))
