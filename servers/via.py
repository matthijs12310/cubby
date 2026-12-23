"""Players with a newer or older Minecraft than the server ("joins" in the settings).

ViaVersion lets newer games in, ViaBackwards older ones, and ViaRewind the very old ones. On Fabric they need ViaFabric.
The supervisor (mc_supervisor.py) uses this file at each start, so there is always the newest version of them.
mc_host.supervisor_code() sends this file along. Standard library only.
"""

import json
import re
import zipfile
from pathlib import Path

import software

MODRINTH = "https://api.modrinth.com/v2/project/{}/version?loaders=%5B%22{}%22%5D"
REWIND_BELOW = (1, 9)
# The makers of ViaVersion warn that a cheater can easily misuse the network code of these. One line for each protocol.
RISKY = (("1.20.5", "1.20.6"), ("1.21", "1.21.1"), ("1.21.2", "1.21.3"), ("1.21.4",))
SETTINGS = {"plugins": "plugins/ViaVersion/config.yml", "mods": "config/viafabric/viaversion.yml"}


def needed(kind: str, version: str, joins: dict, geyser: list[str]) -> list[str]:
    """`geyser`: the versions that Geyser speaks, when it can't speak to this server by itself."""
    newer, older = joins.get("newer"), _older(version, joins)
    if not (newer or older or geyser):
        return []
    names = ["fabric-api", "viafabric", "viaversion"] if kind == "fabric" else ["viaversion"]
    if older or geyser:
        names.append("viabackwards")
    if older and software.vtuple(older) < REWIND_BELOW:
        names.append("viarewind")
    return names


def blocked(version: str, joins: dict, geyser: list[str]) -> list[str]:
    """Who may not join, in the words of ViaVersion: "<1.20" is everything before it. Geyser joins like a player."""
    number = software.vtuple
    lowest = min([_older(version, joins) or version, *geyser], key=number)
    block = [f"<{lowest}"]
    highest = None
    if not joins.get("newer"):
        highest = max([version, *geyser], key=number)
        block.append(f">{highest}")
    if joins.get("risky") or any(version in same for same in RISKY):  # then blocking the others does not help
        return block
    for same in RISKY:
        is_in_range = number(same[-1]) >= number(lowest) and (not highest or number(same[0]) <= number(highest))
        if is_in_range and not set(geyser) & set(same):
            block.append(same[0])
    return block


def jars(kind: str, version: str, joins: dict, geyser: list[str], server: Path, saved: Path, download, http_json) -> list[Path]:
    """What the server must load, without what you have in its folder yourself. `saved` is on the Volume."""
    folder = software.KINDS[kind]["folder"]
    names = needed(kind, version, joins, geyser)
    if names and joins:
        _write_blocked(server / SETTINGS[folder], blocked(version, joins, geyser))
    yours = own_names(server / folder)
    loader = "fabric" if kind == "fabric" else "paper"
    return [_newest(name, loader, version, saved, download, http_json) for name in names if name not in yours]


def own_names(folder: Path) -> set[str]:
    """What you have in the folder of the server yourself."""
    return {name for jar in folder.glob("*.jar") if (name := own_name(jar))}


def own_name(jar: Path) -> str:
    """How a plugin or mod calls itself."""
    try:
        with zipfile.ZipFile(jar) as z:
            if "fabric.mod.json" in z.namelist() and jar.parent.name == "mods":
                return json.loads(z.read("fabric.mod.json").decode(), strict=False)["id"].lower()
            return re.search(r"(?m)^name:\s*[\"']?([\w-]+)", z.read("plugin.yml").decode())[1].lower()
    except Exception:
        return ""


def _older(version: str, joins: dict) -> str:
    """From which version on older games can join. "" when they can't."""
    older = joins.get("older") or ""
    return older if older and software.vtuple(older) < software.vtuple(version) else ""


def _newest(name: str, loader: str, version: str, saved: Path, download, http_json) -> Path:
    """The newest release that knows this version. Else a test build. ViaVersion and its helpers also have the newest
    release when none knows it, but the mods for Fabric itself must be made for this version."""
    try:
        found = http_json(MODRINTH.format(name, loader))
        releases = [one for one in found if one["version_type"] == "release"]
        known = [one for one in [*releases, *found] if version in one["game_versions"]]
        if not known and name in ("fabric-api", "viafabric"):
            raise RuntimeError(f"there is none for Minecraft {version}")
        best = (known or releases or found)[0]
        number = re.sub(r"[^\w.-]", "_", best["version_number"])
        jar = saved / f"via-{loader}-{name}-{number}.jar"
        if not jar.exists():
            download(best["files"][0]["url"], jar)
        return jar
    except Exception as error:
        old = sorted(saved.glob(f"via-{loader}-{name}-*.jar"), key=lambda path: path.stat().st_mtime)
        if not old or name in ("fabric-api", "viafabric"):
            raise RuntimeError(f"{name} could not be downloaded: {str(error)[:120]}") from error
        return old[-1]


def _write_blocked(file: Path, block: list[str]) -> None:
    """Changes one line. ViaVersion adds everything that is not there."""
    line = f"block-versions: {json.dumps(block)}\n"
    text = file.read_text(encoding="utf-8") if file.exists() else ""
    text, count = re.subn(r"(?m)^block-versions:.*\n?(?:[ \t]*-.*\n?)*", lambda _: line, text, count=1)
    if not count:
        text = f"{text.rstrip()}\n{line}".lstrip()
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(text, encoding="utf-8")
