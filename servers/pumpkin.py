"""PumpkinMC: a Minecraft server in Rust. No Java, so it starts in a second, but not all of Minecraft works in it yet.
It has a settings file of its own (pumpkin.toml), and other lines in its log. The supervisor uses this file
(mc_host.supervisor_code() sends it along). Standard library only.
"""

import json
import re
from pathlib import Path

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


def write_settings(server: Path, props: dict) -> None:
    """`props` has the names of server.properties, as all other kinds use them."""
    values = []
    for name, value in props.items():
        if name not in NAMES or (name == "level-seed" and not value):
            continue
        if name in ("difficulty", "gamemode"):
            value = str(value).capitalize()
        elif name in ("view-distance", "simulation-distance"):
            value = max(2, min(32, int(value)))
        values.append((*NAMES[name], value))
    _change(server, values + ALWAYS)


def behind_proxy(server: Path, port: int, secret: str) -> None:
    """Only a proxy on this machine reaches it, and the proxy checks the accounts."""
    _change(server, [
        ("networking.java", "address", f"127.0.0.1:{port}"),
        ("networking.java", "online_mode", False),
        ("networking.proxy", "enabled", True),
        ("networking.proxy.velocity", "enabled", True),
        ("networking.proxy.velocity", "secret", secret),
    ])
