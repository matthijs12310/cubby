"""Bedrock: the Minecraft of phones, consoles and Windows. It joins over UDP, which only playit.gg can bring to Modal.

Two ways, and the supervisor (mc_supervisor.py) uses this file for both:
- A Java server that lets Bedrock players in too: Geyser translates, and Floodgate lets them in without a Java account.
- Microsoft's own server (the kind "bedrock"), only for Bedrock players.

The game asks http://<address>:19132 how to reach the server, and playit.gg brings that here. The rest goes over UDP, at
the port that playit.gg gave us: the whole address is like "some-name.tun.ply.gg:29889". Players type only the name.
mc_host.supervisor_code() sends this file along. Standard library only.
"""

import json
import re
import shutil
import socket
import time
import urllib.request
import zipfile
from pathlib import Path

PORT = 19132  # players see this one too: it is what the game fills in by itself
GEYSER = "https://download.geysermc.org/v2/projects/{}/versions/latest/builds/latest"
MODRINTH = "https://api.modrinth.com/v2/project/{}/version?loaders=%5B%22{}%22%5D"

PROGRAM = Path("/tmp/bedrock")  # unpacked on the machine itself
PLAYERS = ".cubby-players.json"  # Xbox number -> name. The server keeps only the numbers of operators
# These stay in the folder of the server, the program finds them through a link. Its worlds are in our folder "world".
FILES = {"allowlist.json": "[]", "permissions.json": "[]"}


def host_of(address: str) -> str:
    """What players type."""
    return address.split(":")[0]


def wait_for_port(is_stopping, log) -> None:
    """After a restart Linux keeps the port closed for up to a minute, and then nobody could join."""
    for second in range(70):
        with socket.socket() as test:
            try:
                test.bind(("0.0.0.0", PORT))
                return
            except OSError:
                if second == 2:
                    log("[manager] Waiting until the Bedrock port is free again.")
        if is_stopping():
            return
        time.sleep(1)


def answers(address: str) -> bool:
    """Does the game get an answer when it asks how to join?"""
    try:
        with urllib.request.urlopen(f"http://{host_of(address)}:{PORT}/v1/join", timeout=4) as answer:
            return answer.status == 200
    except OSError:
        return False


# ---- a Java server

def geyser_settings(address: str) -> dict:
    """Geyser takes these variables in place of what is in its config.yml, so that file stays yours."""
    return {
        "GEYSER_BEDROCK_ADDRESS": "0.0.0.0",
        "GEYSER_BEDROCK_PORT": str(PORT),
        "GEYSER_BEDROCK_TRANSPORT": "nethernet",
        "GEYSER_BEDROCK_SIGNALING_MODE": "builtin",
        "GEYSER_BEDROCK_SIGNALING_ADVERTISE_ADDRESSES": address,
        "GEYSER_BEDROCK_SIGNALING_STUN_DISCOVERY": "false",
        "GEYSER_JAVA_AUTH_TYPE": "floodgate",
    }


def plugins(version: str, folder: Path, saved: Path, download, http_json) -> list[Path]:
    """The plugins this server needs, without those you have in `folder` yourself. `saved` is on the Volume."""
    yours = {name for jar in folder.glob("*.jar") if (name := _plugin_name(jar))}
    needed = ["geyser", "floodgate"]
    if not _is_geyser_for(version, http_json):  # ViaVersion translates between versions of Java
        needed += ["viaversion", "viabackwards"]
    jars = []
    for name in needed:
        if name in yours or f"{name}-spigot" in yours:
            continue
        try:
            jar, url = (_newest_geyser if name in ("geyser", "floodgate") else _newest_via)(name, version, http_json)
            jar = saved / f"bedrock-{jar}"
            if not jar.exists():
                download(url, jar)
        except Exception as error:
            old = sorted(saved.glob(f"bedrock-{name}-*.jar"), key=lambda path: path.stat().st_mtime)
            if not old:
                raise RuntimeError(f"{name} could not be downloaded: {str(error)[:120]}") from error
            jar = old[-1]
        jars.append(jar)
    return jars


def _plugin_name(jar: Path) -> str:
    try:
        with zipfile.ZipFile(jar) as z:
            return re.search(r"(?m)^name:\s*[\"']?([\w-]+)", z.read("plugin.yml").decode())[1].lower()
    except Exception:
        return ""


def _is_geyser_for(version: str, http_json) -> bool:
    """Geyser speaks one version of Java. Its Fabric download says which."""
    try:
        return version in http_json(MODRINTH.format("geyser", "fabric"))[0]["game_versions"]
    except Exception:
        return False  # with ViaVersion it works anyway


def _newest_geyser(name: str, version: str, http_json) -> tuple[str, str]:
    url = GEYSER.format(name)
    build = http_json(url)
    return f"{name}-{build['version']}-{build['build']}.jar", f"{url}/downloads/spigot"


def _newest_via(name: str, version: str, http_json) -> tuple[str, str]:
    """The newest release that knows this version. Else a test build, and else the newest release."""
    found = http_json(MODRINTH.format(name, "paper"))
    releases = [one for one in found if one["version_type"] == "release"]
    known = [one for one in [*releases, *found] if version in one["game_versions"]]
    best = (known or releases or found)[0]
    number = re.sub(r"[^\w.-]", "_", best["version_number"])
    return f"{name}-{number}.jar", best["files"][0]["url"]


# ---- Microsoft's own server

def prepare(package: Path, server: Path, give) -> Path:
    """Unpacks the program, and links it to the files in the folder of the server. `give` makes it the user's own."""
    program = PROGRAM / package.stem
    if not program.exists():  # there already after a restart on this machine
        unfinished = PROGRAM / "unfinished"
        shutil.rmtree(unfinished, ignore_errors=True)
        with zipfile.ZipFile(package) as z:
            z.extractall(unfinished)
        (unfinished / "bedrock_server").chmod(0o755)
        unfinished.rename(program)
        give(program)
    if not (server / "server.properties").exists():
        shutil.copyfile(program / "server.properties", server / "server.properties")
    for name, empty in FILES.items():
        if not (server / name).exists():
            (server / name).write_text(empty)
    (server / "world").mkdir(exist_ok=True)
    for link, target in {**{name: name for name in ("server.properties", *FILES)}, "worlds": "world"}.items():
        link = program / link
        if not link.is_symlink():
            shutil.rmtree(link) if link.is_dir() else link.unlink(missing_ok=True)
            link.symlink_to(server / target)
    return program


def command(program: Path) -> list[str]:
    return ["env", "-C", str(program), "LD_LIBRARY_PATH=.", "./bedrock_server"]  # it only finds its files from there


def write_settings(server: Path, props: dict, address: str) -> None:
    """server.properties. What you add there yourself stays."""
    mode = props.get("gamemode")
    ours = {
        "server-name": (props.get("motd") or "A Cubby server").replace(";", ","),
        "gamemode": mode if mode in ("survival", "creative", "adventure") else "survival",
        "difficulty": props.get("difficulty") or "normal",
        "max-players": max(1, int(props.get("max-players") or 10)),
        "view-distance": max(5, int(props.get("view-distance") or 10)),
        "level-seed": props.get("level-seed") or "",
        "allow-list": str(bool(props.get("white-list"))).lower(),
        "level-name": "world",
        "online-mode": "true",
        "enable-lan-visibility": "true",  # without it, the game gets no answer to "how do I join?"
        "server-port": PORT,
    }
    if address:
        ours["server-public-ip"] = socket.gethostbyname(host_of(address))  # it takes no name here
        ours["server-udp-ports"] = f"{address.split(':')[1]}:{PORT}"
    path = server / "server.properties"
    old = path.read_text(encoding="utf-8", errors="replace").splitlines()
    kept = [line for line in old if line.split("=", 1)[0].strip() not in (*ours, "server-public-ip", "server-udp-ports")]
    path.write_text("\n".join([*kept, *(f"{key}={value}" for key, value in ours.items())]) + "\n", encoding="utf-8")


# ---- its log

READY_RE = re.compile(r"^\[[^\]]+ INFO\] Server started\.$")
JOIN_RE = re.compile(r"^\[[^\]]+ INFO\] Player connected: ([^,]{1,40}), xuid: (\d+)")
LEFT_RE = re.compile(r"^\[[^\]]+ INFO\] Player disconnected: ([^,]{1,40}), xuid: (\d+)")
ALLOWLIST_RE = re.compile(r"^\[[^\]]+ INFO\] Turned (on|off) the allowlist")
COPY_NOW = "Data saved. Files are now ready to be copied."  # the next line has the files


def files_to_copy(line: str) -> dict[str, int]:
    """"world/db/000005.ldb:786, world/level.dat:3074": while the server runs, only this much of each file is good."""
    return {name: int(size) for name, size in re.findall(r"([^,:]+):(\d+)(?:, |$)", line)}


# ---- its players

NAME_RE = re.compile(r"[^\"\\,\x00-\x1f]{1,20}")  # an Xbox name can have spaces


def _read(path: Path, empty):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty


def _write(path: Path, content) -> None:
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False), encoding="utf-8")


def remember(server: Path, name: str, number: str) -> None:
    known = _read(server / PLAYERS, {})
    if known.get(number) != name:
        _write(server / PLAYERS, {**known, number: name})


def lists(allowlist: list, permissions: list, known: dict) -> dict:
    """What the page shows, from the three files."""
    operators = [str(row.get("xuid")) for row in permissions if row.get("permission") == "operator"]
    return {
        "whitelist": [str(row["name"]) for row in allowlist if row.get("name")],
        "ops": [known.get(number, number) for number in operators],
        "banned": [],
    }


def player_lists(server: Path) -> dict:
    return lists(_read(server / "allowlist.json", []), _read(server / "permissions.json", []), _read(server / PLAYERS, {}))


def set_operator(server: Path, name: str, is_operator: bool) -> bool:
    """False: we don't know this player yet. The command "op" only works for who is online."""
    known = _read(server / PLAYERS, {})
    number = next((number for number, other in known.items() if other.lower() == name.lower()), name if name.isdigit() else "")
    if not number:
        return False
    rows = [row for row in _read(server / "permissions.json", []) if str(row.get("xuid")) != number]
    _write(server / "permissions.json", rows + ([{"permission": "operator", "xuid": number}] if is_operator else []))
    return True
