"""The kinds of Minecraft and Terraria server, and where their files come from.

Used by the dashboard, and by the supervisor (mc_host.supervisor_code() sends this file along). Standard library only.
"""

import json
import re
import urllib.request

UA = "cubby (minecraft manager)"
FILL_API = "https://fill.papermc.io/v3/projects"
PURPUR_API = "https://api.purpurmc.org/v2/purpur"
MOJANG = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FABRIC_API = "https://meta.fabricmc.net/v2/versions"
NEOFORGE = "https://maven.neoforged.net"
PUMPKIN = "https://github.com/Pumpkin-MC/Pumpkin/releases"
TERRARIA = "https://terraria.org/api"
TSHOCK = "https://github.com/Pryaxis/TShock/releases"
TMODLOADER = "https://github.com/tModLoader/tModLoader/releases"
BEDROCK = "https://net-secondary.web.minecraft-services.net/api/v1.0/download/links"

# folder: where plugins or mods go. loaders: what Modrinth calls them.
KINDS = {
    "paper": {"name": "Paper", "folder": "plugins", "loaders": ["paper", "spigot", "bukkit"]},
    "purpur": {"name": "Purpur", "folder": "plugins", "loaders": ["purpur", "paper", "spigot", "bukkit"]},
    "folia": {"name": "Folia", "folder": "plugins", "loaders": ["folia"]},
    "fabric": {"name": "Fabric", "folder": "mods", "loaders": ["fabric"]},
    "neoforge": {"name": "NeoForge", "folder": "mods", "loaders": ["neoforge"]},
    "vanilla": {"name": "Vanilla", "folder": "", "loaders": []},
    "pumpkin": {"name": "Pumpkin", "folder": "", "loaders": []},  # servers/pumpkin.py
    "bedrock": {"name": "Bedrock", "folder": "", "loaders": []},  # servers/bedrock.py
    "terraria": {"name": "Terraria", "folder": "", "loaders": []},  # servers/terraria.py
    "tshock": {"name": "TShock", "folder": "", "loaders": []},
    "tmodloader": {"name": "tModLoader", "folder": "mods", "loaders": []},  # servers/tmodloader.py
}
TERRARIA_KINDS = {"terraria", "tshock", "tmodloader"}
ALONE = {"pumpkin", "bedrock", *TERRARIA_KINDS}  # its worlds and those of the other kinds do not mix
NOT_PAPER = ("1.17", "1.7.10")  # 1.17 runs only on Java 16 (use 1.17.1), and 1.7.10 has a Log4j that can not be made safe
MINEKUBE_PLUGIN = ("paper", "purpur")  # what the Minekube plugin works on, from 1.17 (it needs Java 17)
# Minekube works from this version on. Where the plugin can't, its proxy runs in front of the server (minekube_gate.py).
MINEKUBE_FROM = {"paper": (1, 17), "purpur": (1, 17), "folia": (1, 19, 4), "fabric": (1, 19, 4), "pumpkin": (26, 4)}
# Geyser lets Bedrock players in on these, from this version on.
GEYSER_FROM = {"paper": (1, 20, 5), "purpur": (1, 20, 5), "folia": (1, 20, 5)}
# ViaVersion lets other versions of Minecraft in (via.py). It needs Java 17. ViaFabric is made for these and all of 26.
VIA_FROM = {"paper": (1, 17), "purpur": (1, 17), "folia": (1, 19, 4), "fabric": (26,)}
VIA_FABRIC_TOO = {"1.17.1", "1.18.2", "1.19.4", "1.20.6", "1.21.11"}
OLDEST = (1, 17)  # older Vanilla and Fabric have the "Log4Shell" hole, and no simple way to close it
NO_LOOKUPS = ["-Dlog4j2.formatMsgNoLookups=true"]  # closes it for 1.17 to 1.18
RELEASE = re.compile(r"[0-9]+(\.[0-9]+)+")


def get(url: str):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode())


def vtuple(v: str) -> tuple:
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4])


def game_of(kind: str) -> str:
    return "Terraria" if kind in TERRARIA_KINDS else "Minecraft"


def can_use_minekube(kind: str, version: str) -> bool:
    return kind in MINEKUBE_FROM and (version == "latest" or vtuple(version) >= MINEKUBE_FROM[kind])


def can_use_geyser(kind: str, version: str) -> bool:
    return kind in GEYSER_FROM and (version == "latest" or vtuple(version) >= GEYSER_FROM[kind])


def can_use_via(kind: str, version: str) -> bool:
    if kind == "fabric" and version in VIA_FABRIC_TOO:
        return True
    return kind in VIA_FROM and (version == "latest" or vtuple(version) >= VIA_FROM[kind])


def neoforge_mc(build: str) -> str:
    """NeoForge 21.4.150 is for Minecraft 1.21.4, 26.3.0.119 for 26.3 and 26.4.1.5 for 26.4.1."""
    n = vtuple(build)
    if n[0] >= 26:
        return f"{n[0]}.{n[1]}" + (f".{n[2]}" if n[2] else "")
    return f"1.{n[0]}" + (f".{n[1]}" if n[1] else "")


def _neoforge() -> dict[str, list[str]]:
    """Minecraft version -> its builds, newest first."""
    out: dict[str, list[str]] = {}
    for b in reversed(get(f"{NEOFORGE}/api/maven/versions/releases/net/neoforged/neoforge")["versions"]):
        if re.fullmatch(r"\d+\.\d+\.\d+(\.\d+)?(-beta)?", b) and vtuple(b)[0] >= 20:
            out.setdefault(neoforge_mc(b), []).append(b)
    return out


def _pumpkin() -> dict[str, str]:
    """Minecraft version -> the newest release for it, like "0.3.0+26.4-26.70" (its own version, Java and Bedrock)."""
    req = urllib.request.Request(f"{PUMPKIN}.atom", headers={"User-Agent": UA})  # the API of GitHub has a low limit
    with urllib.request.urlopen(req, timeout=30) as r:
        found = re.findall(r"/releases/tag/([0-9.]+)(?:%2B|\+)([0-9.]+)-([0-9.]+)\"", r.read().decode())
    out: dict[str, str] = {}
    for own, java, bedrock in sorted(found, key=lambda f: vtuple(f[0]), reverse=True):
        out.setdefault(java, f"{own}+{java}-{bedrock}")
    return out


def _web(url: str) -> str:
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=30) as r:
        return r.read().decode()


def _terraria() -> dict[str, str]:
    """Only the newest version, because friends with the newest game can't join an older server.
    Version -> the name of its file: "terraria-server-1462.zip" is 1.4.6.2."""
    file = get(f"{TERRARIA}/get/dedicated-servers-names")[0]
    a, b, c, d = re.fullmatch(r"terraria-server-(\d)(\d)(\d)(\d+)\.zip", file).groups()
    return {f"{a}.{b}.{c}.{d}": file}


def _tshock() -> dict[str, str]:
    """Terraria version -> the newest TShock for it."""
    found = re.findall(r'/releases/tag/v([0-9.]+)"/>\s*<title>TShock [0-9.]+ for Terraria ([0-9.]+)</title>', _web(f"{TSHOCK}.atom"))
    out: dict[str, str] = {}
    for own, game in sorted(found, key=lambda f: vtuple(f[0]), reverse=True):
        out.setdefault(game, own)
    return out


def _tmodloader() -> str:
    """Only the newest one, because Steam gives that one to your friends. "2026.10.3.1" is from October 2026."""
    request = urllib.request.Request(f"{TMODLOADER}/latest", headers={"User-Agent": UA}, method="HEAD")
    with urllib.request.urlopen(request, timeout=30) as r:
        return r.url.rsplit("/v", 1)[1]


def _bedrock() -> dict[str, str]:
    """Only the newest version, because the game on a phone or console updates by itself. Version -> its address."""
    links = get(BEDROCK)["result"]["links"]
    url = next(link["downloadUrl"] for link in links if link["downloadType"] == "serverBedrockLinux")
    return {re.search(r"bedrock-server-([0-9.]+)\.zip", url)[1]: url}


def versions(kind: str) -> list[str]:
    """All versions of the game, newest first."""
    if kind in ("paper", "folia"):
        found = [v for g in get(f"{FILL_API}/{kind}")["versions"].values() for v in g]
    elif kind == "purpur":
        found = get(PURPUR_API)["versions"]
    elif kind == "fabric":
        found = [v["version"] for v in get(f"{FABRIC_API}/game") if v["stable"] and vtuple(v["version"]) >= OLDEST]
    elif kind == "neoforge":
        found = list(_neoforge())
    elif kind == "pumpkin":
        found = list(_pumpkin())
    elif kind == "bedrock":
        found = list(_bedrock())
    elif kind == "terraria":
        found = list(_terraria())
    elif kind == "tshock":
        found = list(_tshock())
    elif kind == "tmodloader":
        found = [_tmodloader()]
    else:
        found = [v["id"] for v in get(MOJANG)["versions"] if v["type"] == "release"]
        found = [v for v in found if vtuple(v) >= OLDEST]
    if kind in ("paper", "purpur"):
        found = [v for v in found if v not in NOT_PAPER]
    return sorted((v for v in found if RELEASE.fullmatch(v)), key=vtuple, reverse=True)


def _stable(kind: str, v: str) -> bool:
    if kind in ("paper", "folia"):
        return any(b.get("channel") == "STABLE" for b in get(f"{FILL_API}/{kind}/versions/{v}/builds"))
    if kind == "purpur":
        return (get(f"{PURPUR_API}/{v}/latest").get("metadata") or {}).get("type") != "experimental"
    return True


def experimental(kind: str, stable=()) -> dict:
    """The versions without a stable build yet: {"exp": [...], "stable": [...]}. `stable`: known before, so not asked again."""
    from concurrent.futures import ThreadPoolExecutor
    found = versions(kind)
    ask = [v for v in found if v not in stable]
    if kind == "neoforge":
        builds = _neoforge()
        good = [any("beta" not in b for b in builds.get(v, [])) for v in ask]
    else:
        with ThreadPoolExecutor(10) as pool:
            good = list(pool.map(lambda v: _stable(kind, v), ask))
    exp = [v for v, ok in zip(ask, good) if not ok]
    return {"exp": exp, "stable": [v for v in found if v not in exp]}


def latest(kind: str, last: str = "") -> str:
    """What "Latest" means: the newest version with a stable build. Never older than `last`, the version of the world."""
    found = versions(kind)
    if last:
        found = [v for v in found if vtuple(v) >= vtuple(last)]
        if not found:
            return last
    if kind == "neoforge":
        builds = _neoforge()
        good = [v for v in found if any("beta" not in b for b in builds.get(v, []))]
    else:
        good = (v for v in found[:8] if _stable(kind, v))
    return next(iter(good), last or found[0])


def _java(v: str) -> int:
    """The Java version Minecraft itself asks for."""
    url = next((x["url"] for x in get(MOJANG)["versions"] if x["id"] == v), "")
    return int((get(url).get("javaVersion") or {}).get("majorVersion") or 21) if url else 21


def _fill_java(kind: str, version: str) -> dict:
    return get(f"{FILL_API}/{kind}/versions/{version}")["version"].get("java") or {}


def _old_java(version: str, java: int) -> int:
    """Old Paper does not run on a new Java. What Paper advises: 8 until 1.11, 11 until 1.16. """
    v = vtuple(version)
    if v >= (1, 17):
        return max(java, 17)
    return 11 if v >= (1, 12) else 8


def _paper_flags(version: str) -> list[str]:
    """Purpur is made from Paper, so what Paper recommends for Java fits it too."""
    try:
        return (_fill_java("paper", version).get("flags") or {}).get("recommended") or []
    except Exception:
        return []


def find(kind: str, version: str) -> dict:
    """The newest build: {"build", "url", "file", "java", "flags", "stable"}."""
    if version not in versions(kind):
        raise RuntimeError(f"{KINDS[kind]['name']} has no version for {game_of(kind)} {version}.")
    if kind in ("paper", "folia"):
        info = _fill_java(kind, version)
        builds = get(f"{FILL_API}/{kind}/versions/{version}/builds")
        good = [b for b in builds if b.get("channel") == "STABLE"]
        b = (good or builds)[0]
        return {"build": str(b["id"]), "url": b["downloads"]["server:default"]["url"], "file": f"{kind}-{version}-{b['id']}.jar",
                "java": _old_java(version, int((info.get("version") or {}).get("minimum") or 21)),
                "flags": (info.get("flags") or {}).get("recommended") or [], "stable": bool(good)}
    if kind == "purpur":
        b = get(f"{PURPUR_API}/{version}/latest")
        return {"build": str(b["build"]), "url": f"{PURPUR_API}/{version}/{b['build']}/download", "file": f"purpur-{version}-{b['build']}.jar",
                "java": _old_java(version, _java(version)), "flags": _paper_flags(version), "stable": (b.get("metadata") or {}).get("type") != "experimental"}
    if kind == "fabric":
        loaders = [x["loader"] for x in get(f"{FABRIC_API}/loader/{version}")]
        found = next((x for x in loaders if x["stable"]), loaders[0])
        loader, installer = found["version"], next(x["version"] for x in get(f"{FABRIC_API}/installer") if x["stable"])
        return {"build": loader, "url": f"{FABRIC_API}/loader/{version}/{loader}/{installer}/server/jar",
                "file": f"fabric-{version}-{loader}-{installer}.jar", "java": _java(version), "flags": NO_LOOKUPS, "stable": found["stable"]}
    if kind == "neoforge":
        builds = _neoforge()[version]
        b = next((x for x in builds if "beta" not in x), builds[0])
        return {"build": b, "url": f"{NEOFORGE}/releases/net/neoforged/neoforge/{b}/neoforge-{b}-installer.jar",
                "file": f"neoforge-{b}-installer.jar", "java": _java(version), "flags": [], "stable": "beta" not in b}
    if kind == "pumpkin":
        release = _pumpkin()[version]
        url = f"{PUMPKIN}/download/{release.replace('+', '%2B')}"
        return {"build": release.split("+")[0], "url": f"{url}/pumpkin-X64-Linux", "file": f"pumpkin-{release}", "java": 0,
                "flags": [], "stable": True, "checksums": f"{url}/checksums.sha256"}
    if kind == "bedrock":
        return {"build": version, "url": _bedrock()[version], "file": f"bedrock-server-{version}.zip", "java": 0, "flags": [],
                "stable": True}
    if kind == "terraria":
        file = _terraria()[version]
        return {"build": version, "url": f"{TERRARIA}/download/pc-dedicated-server/{file}", "file": file, "java": 0, "flags": [],
                "stable": True}
    if kind == "tshock":
        own = _tshock()[version]
        path = re.search(r'href="([^"]+-linux-x64-[^"]+\.zip)"', _web(f"{TSHOCK}/expanded_assets/v{own}"))
        if not path:
            raise RuntimeError(f"TShock {own} has no version for Linux.")
        return {"build": own, "url": f"https://github.com{path[1]}", "file": f"tshock-{own}-{version}.zip", "java": 0, "flags": [],
                "stable": True}
    if kind == "tmodloader":
        return {"build": version, "url": f"{TMODLOADER}/download/v{version}/tModLoader.zip", "file": f"tmodloader-{version}.zip",
                "java": 0, "flags": [], "stable": True}
    d = get(next(x["url"] for x in get(MOJANG)["versions"] if x["id"] == version))
    if "server" not in d.get("downloads", {}):
        raise RuntimeError(f"Mojang has no server for Minecraft {version}.")
    return {"build": d["downloads"]["server"]["sha1"][:7], "url": d["downloads"]["server"]["url"], "file": f"vanilla-{version}.jar",
            "java": int((d.get("javaVersion") or {}).get("majorVersion") or 21), "flags": NO_LOOKUPS, "stable": True}
