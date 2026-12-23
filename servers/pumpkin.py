"""PumpkinMC: a Minecraft server in Rust. No Java, so it starts in a second, but not all of Minecraft works in it yet.
It has a settings file of its own (pumpkin.toml), and other lines in its log. The supervisor uses this file
(mc_host.supervisor_code() sends it along). Standard library only.
"""

import hashlib
import json
import re
import secrets
import threading
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import UUID

MOJANG = "https://sessionserver.mojang.com/session/minecraft/hasJoined"  # is this really that player?
ACCOUNT_QUERY = "username={username}&serverId={server_hash}"
PROFILE = "https://api.mojang.com/users/profiles/minecraft/"
LISTS = "data"  # the folder with ops.json, whitelist.json and banned-players.json

# Its log: "17:26:59  INFO Steve joined the game". Answers to commands have no time in front.
JOIN_RE = re.compile(r"^[\d:]+ +INFO (\w{2,16}) joined the game$")
LEFT_RE = re.compile(r"^[\d:]+ +INFO (\w{2,16}) left the game$")
DONE_RE = re.compile(r"^[\d:]+ +INFO Server is now running\.()")
ANSWER_RE = re.compile(r"^(?![\d:]+ +[A-Z]+ )(.+)$")

# Name in server.properties -> section and name in pumpkin.toml.
NAMES = {
    "motd": ("networking.java", "motd"),
    "max-players": ("networking.java", "max_players"),
    "view-distance": ("networking.java", "view_distance"),
    "simulation-distance": ("networking.java", "simulation_distance"),
    "online-mode": ("networking.java", "online_mode"),
    "difficulty": ("", "default_difficulty"),
    "gamemode": ("", "default_gamemode"),
    "white-list": ("", "white_list"),
    "hardcore": ("", "hardcore"),
    "allow-flight": ("", "allow_flight"),
    "spawn-protection": ("", "spawn_protection"),
    "accepts-transfers": ("", "accepts_transfers"),
    "level-seed": ("", "seed"),
    "pvp": ("pvp", "enabled"),
}
ALWAYS = [
    ("networking.java", "address", "0.0.0.0:25565"),  # the tunnel goes to this port
    ("networking.proxy", "enabled", False),
    ("networking.proxy.velocity", "enabled", False),
    ("networking.bedrock", "enabled", False),  # needs UDP, which Modal does not have
    ("world.chunk", "type", "anvil"),  # the files of normal Minecraft, so a backup opens there too
    ("telemetry", "enabled", False),
    ("update_checker", "enabled", False),  # a new version comes with the next start
    ("commands", "use_tty", False),
    ("logging", "color", False),
]


def _set(lines: list[str], section: str, name: str, value) -> None:
    """Sets one value in the lines of a TOML file. Everything else stays as it is."""
    new = f"{name} = {json.dumps(value, ensure_ascii=False)}"
    start = 0
    if section:
        headers = [line.strip() for line in lines]
        if f"[{section}]" not in headers:
            lines += ["", f"[{section}]"]
            headers = [line.strip() for line in lines]
        start = headers.index(f"[{section}]") + 1
    end = next((i for i in range(start, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    for i in range(start, end):
        if lines[i].split("=", 1)[0].strip() == name:
            lines[i] = new
            return
    lines.insert(start, new)


def _change(server: Path, values: list[tuple]) -> None:
    path = server / "pumpkin.toml"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    for section, name, value in values:
        _set(lines, section, name, value)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_settings(server: Path, props: dict, accounts_url: str = "") -> None:
    """`props` has the names of server.properties, as all other kinds use them. `accounts_url` is that of Accounts."""
    values = []
    for name, value in props.items():
        if name not in NAMES or (name == "level-seed" and not value):
            continue
        if name in ("difficulty", "gamemode"):
            value = str(value).capitalize()
        elif name in ("view-distance", "simulation-distance"):
            value = max(2, min(32, int(value)))
        values.append((*NAMES[name], value))
    if accounts_url:  # it asks Mojang itself when that address does not answer, for example on your own computer
        values += [("networking.java.authentication", "url", accounts_url),
                   ("networking.java.authentication", "fallbacks", [f"{MOJANG}?{ACCOUNT_QUERY}"])]
    _change(server, values + ALWAYS)


def behind_proxy(server: Path, port: int, secret: str) -> None:
    """Only a proxy on this machine reaches it, and the proxy checks the accounts. "online_mode" stays as it is: the
    commands need it to find the real UUID of a name."""
    _change(server, [
        ("networking.java", "address", f"127.0.0.1:{port}"),
        ("networking.proxy", "enabled", True),
        ("networking.proxy.velocity", "enabled", True),
        ("networking.proxy.velocity", "secret", secret),
    ])


class Accounts:
    """The log of Pumpkin does not say who the whitelist refused. So Pumpkin asks us if a player is real, and we ask
    Mojang. `came(name, uuid)` gets every real player who wants to join."""

    def __init__(self, came):
        path = f"/{secrets.token_urlsafe(16)}"

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_):
                pass

            def do_GET(self):
                asked = urllib.parse.urlsplit(self.path)
                if asked.path != path:
                    return self.send_error(404)
                try:
                    with urllib.request.urlopen(f"{MOJANG}?{asked.query}", timeout=4) as answer:
                        code, body = answer.status, answer.read()
                except urllib.error.HTTPError as error:
                    code, body = error.code, b""
                except OSError:
                    code, body = 503, b""  # then Pumpkin asks Mojang itself
                if code == 200:
                    try:
                        player = json.loads(body)
                        came(player["name"], str(UUID(player["id"])))
                    except Exception as error:
                        print(f"[manager] {error}", flush=True)
                self.send_response(code)
                if code != 204:
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        web = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{web.server_port}{path}?{ACCOUNT_QUERY}"


def _rows(path: Path) -> list[dict]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def must_ask(server: Path, uuid: str) -> bool:
    """Does the whitelist refuse this player? Not for banned players: they may not ask."""
    return not any(row.get("uuid") == uuid for name in ("whitelist", "ops", "banned-players")
                   for row in _rows(server / LISTS / f"{name}.json"))


def offline_uuid(name: str) -> str:
    """The UUID of a player on a server that does not check accounts. It is made from the name."""
    raw = bytearray(hashlib.md5(f"OfflinePlayer:{name}".encode()).digest())
    raw[6], raw[8] = raw[6] & 0x0F | 0x30, raw[8] & 0x3F | 0x80
    return str(UUID(bytes=bytes(raw)))


def repair_uuids(server: Path) -> None:
    """Before version 0.21, commands behind Minekube wrote such a UUID in the lists, so these players could not join."""
    real: dict[str, str] = {}
    for file in ("whitelist", "ops", "banned-players", "usercache"):
        path = server / LISTS / f"{file}.json"
        rows = _rows(path)
        wrong = [row for row in rows if row.get("name") and row.get("uuid") == offline_uuid(row["name"])]
        for row in wrong:
            name = row["name"]
            if name not in real:
                try:
                    with urllib.request.urlopen(PROFILE + urllib.parse.quote(name), timeout=8) as answer:
                        real[name] = str(UUID(json.load(answer)["id"]))
                except (OSError, ValueError, KeyError):
                    real[name] = ""  # nobody has this name, or Mojang does not answer
            row["uuid"] = real[name] or row["uuid"]
        if wrong:
            new = path.with_suffix(".tmp")
            new.write_text(json.dumps(rows, indent=2), encoding="utf-8")
            new.replace(path)
