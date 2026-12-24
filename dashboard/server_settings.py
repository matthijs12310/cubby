"""The settings ("config") of a Minecraft or Terraria server. Everything the page sends goes through clean_config()."""

import re
import secrets

from servers import pricing, software
from servers.mc_host import uses_bedrock

from .themes import THEMES

EXTRA_MEMORY_MB = 1024  # what Java itself and our supervisor need, on top of the memory for Minecraft
PLAYER_NAME = re.compile(r"^[A-Za-z0-9_]{1,16}$")
HIDDEN_KEY = "********"  # the page shows this instead of a saved playit key

# The settings of the game that the page may change, with their type. The names are those of server.properties.
PROPERTY_TYPES = {
    "motd": "text",
    "difficulty": ("peaceful", "easy", "normal", "hard"),
    "gamemode": ("survival", "creative", "adventure", "spectator"),
    "max-players": "number",
    "view-distance": "number",
    "simulation-distance": "number",
    "spawn-protection": "number",
    "pvp": "switch",
    "online-mode": "switch",
    "white-list": "switch",
    "hardcore": "switch",
    "allow-flight": "switch",
    "level-seed": "text",
    # Only Terraria
    "password": "text",
    "world-size": ("small", "medium", "large"),
    "world-mode": ("classic", "expert", "master", "journey"),
}
DEFAULT_PROPERTIES = {
    "motd": "A Cubby server", "difficulty": "normal", "gamemode": "survival", "max-players": 10,
    "view-distance": 10, "pvp": True, "online-mode": True, "white-list": False,
}
TERRARIA_PROPERTIES = {"motd": "", "max-players": 8, "password": "", "world-size": "medium", "world-mode": "classic"}
BEDROCK_PROPERTIES = {
    "motd": "A Cubby server", "difficulty": "normal", "gamemode": "survival", "max-players": 10, "view-distance": 10,
    "white-list": False,
}
FOR_A_NEW_WORLD = ("level-seed", "world-size", "world-mode")
ICONS = {"", "sword", "pick", "tree", "castle", "gem", "flame", "crown", "heart", "star", "ghost", "peak", "rocket", "flag"}


def kind_of(config: dict) -> str:
    """Paper, Fabric and so on. Servers made before there was a choice are Paper."""
    return config.get("kind") or "paper"


def default_properties(config: dict) -> dict:
    if kind_of(config) == "bedrock":
        return BEDROCK_PROPERTIES
    return TERRARIA_PROPERTIES if kind_of(config) in software.TERRARIA_KINDS else DEFAULT_PROPERTIES


def with_defaults(config: dict) -> dict:
    """Servers made before the "flex" type existed get the cheap defaults."""
    config = {"mode": "flex", "cpu_min": 0.5, "restart_at_end": True, "backup_hours": 24, **config}
    config["cpu"] = float(config.get("cpu") or 2)
    config["cpu_min"] = min(float(config["cpu_min"]), config["cpu"])
    return config


def cost_per_hour(config: dict, region: str | None) -> dict:
    """"low": a quiet server, only the reserved CPU. "high": all of its CPU in use."""
    rate = pricing.mc_rates(region)[config["mode"]]
    memory = (int(config["ram_mb"]) + EXTRA_MEMORY_MB) / 1024 * rate["gib"]
    return {
        "low": round(config["cpu_min"] * rate["cpu"] + memory, 4),
        "high": round(config["cpu"] * rate["cpu"] + memory, 4),
    }


def public_config(config: dict, region: str | None) -> dict:
    """The config as the page gets it: without the keys of playit.gg and Minekube."""
    public = {key: value for key, value in config.items() if key not in ("playit_secret", "minekube_key")}
    public["playit_secret_set"] = bool(config.get("playit_secret"))
    public["kind"] = kind_of(config)
    public["bedrock"] = uses_bedrock(config)
    public["cost_hour"] = cost_per_hour(config, region)
    return public


def forget_playit(config: dict) -> None:
    for key in ("playit_secret", "playit_address", "playit_tunnel", "playit_problem",
                "playit_bedrock_address", "playit_bedrock_tunnel", "playit_bedrock_problem"):
        config.pop(key, None)


def clean_config(sent: dict, old: dict | None = None) -> dict:
    """The new config: `old` with the changes in `sent`. Wrong values are corrected or left out.
    Without `old` it is a new server, and everything that was not sent gets a default."""
    config = dict(old or {})
    is_new = not old

    def changes(key: str) -> bool:
        return key in sent or is_new

    if changes("name"):
        config["name"] = re.sub(r"\s+", " ", str(sent.get("name") or "").strip())[:40] or "Minecraft server"
    _set_kind(config, sent, old)
    if changes("version"):
        version = str(sent.get("version") or "latest").strip()
        config["version"] = version if re.fullmatch(r"[0-9][0-9.]{0,15}", version) else "latest"
    _set_size(config, sent, changes)
    if changes("idle_min"):
        minutes = sent.get("idle_min")
        config["idle_min"] = _between(0, int(10 if minutes is None else minutes), 240)
    if changes("max_hours"):
        config["max_hours"] = round(_between(3 / 60, float(sent.get("max_hours") or 8), 23), 4)
    if changes("restart_at_end"):  # after the longest run, when somebody plays
        config["restart_at_end"] = bool(sent.get("restart_at_end", True))
    if is_new:
        config["first_time"] = True  # the page shows something when it is on for the first time
    elif sent.get("first_time") is False:
        config.pop("first_time", None)
    if changes("backup_hours"):  # 0: no automatic backups
        hours = sent.get("backup_hours")
        config["backup_hours"] = _between(0, int(24 if hours is None else hours), 168)
    _set_address(config, sent, changes)
    if "bedrock" in sent:  # a Java server that also lets Bedrock players in, see servers/bedrock.py
        config["bedrock"] = bool(sent["bedrock"])
    if isinstance(sent.get("joins"), dict):  # players with another version of Minecraft, see servers/via.py
        joins = sent["joins"]
        older = str(joins.get("older") or "")
        config["joins"] = {"newer": bool(joins.get("newer")), "older": older if software.RELEASE.fullmatch(older) else "",
                           "risky": bool(joins.get("risky"))}
    if changes("props"):
        properties = dict(default_properties(config) if is_new else config.get("props") or {})
        properties.update(_clean_properties(sent.get("props")))
        config["props"] = properties
    if sent.get("icon") in ICONS:
        config["icon"] = sent["icon"]
    if isinstance(sent.get("look"), dict):
        config["look"] = _clean_friends_page(sent["look"], config.get("look") or {})
    if isinstance(sent.get("allow"), list):  # these players go on the whitelist at the first start
        names = [name for name in sent["allow"] if isinstance(name, str) and PLAYER_NAME.fullmatch(name)]
        config["allow"] = list(dict.fromkeys(names))[:50]
    if "draft" in sent:  # still in the steps of "New". Keeps what the page needs to go on.
        config["draft"] = "playit" if sent["draft"] == "playit" else "yes"
        if not sent["draft"]:
            del config["draft"]
    return with_defaults(config)


def _between(lowest, value, highest):
    return max(lowest, min(highest, value))


def _set_kind(config: dict, sent: dict, old: dict | None) -> None:
    kind = sent.get("kind") if sent.get("kind") in software.KINDS else None
    if not old or ("kind" in sent and old.get("draft")):
        config["kind"] = kind or "paper"
    elif kind and kind != kind_of(old) and not {kind, kind_of(old)} & software.ALONE:
        config["kind"] = kind
        config["was"] = old.get("was") or kind_of(old)  # the next start makes a backup first


def _set_size(config: dict, sent: dict, changes) -> None:
    if changes("ram_mb"):
        config["ram_mb"] = _between(1024, int(sent.get("ram_mb") or 3072) // 512 * 512, 32768)
    if changes("cpu"):
        config["cpu"] = _between(1.0, float(sent.get("cpu") or 2), 16.0)
    if changes("cpu_min"):
        config["cpu_min"] = _between(0.25, float(sent.get("cpu_min") or 0.5), 8.0)
    if changes("mode"):
        config["mode"] = "steady" if sent.get("mode") == "steady" else "flex"


def _set_address(config: dict, sent: dict, changes) -> None:
    """How friends join: over Modal, playit.gg or Minekube."""
    before = config.get("address")
    if changes("address"):
        config["address"] = sent.get("address") if sent.get("address") in ("playit", "minekube") else "modal"
    if sent.get("minekube_name"):
        config["minekube_name"] = clean_minekube_name(str(sent["minekube_name"]))
    if config["address"] == "minekube" and not _can_use_minekube(config):
        config["address"] = "modal"
    if config["address"] == "minekube" and not config.get("minekube_name"):
        config["minekube_name"] = clean_minekube_name(f"{config['name'][:11]}-{secrets.token_hex(2)}")
    if "playit_secret" in sent:
        key = str(sent.get("playit_secret") or "").strip()[:200]
        if key and key != HIDDEN_KEY and key != config.get("playit_secret"):  # typed in by hand
            forget_playit(config)
            config.update(playit_secret=key, address="playit")
    if config["address"] == "playit" and not config.get("playit_secret"):
        config["address"] = "modal"  # only possible after playit is connected
    if config["address"] != before:  # Bedrock players only get an address when you ask for it, and it takes a place
        config["bedrock"] = False


def _can_use_minekube(config: dict) -> bool:
    return software.can_use_minekube(kind_of(config), config["version"])


def clean_minekube_name(text: str) -> str:
    """Part of the address. Minekube takes 4 to 16 letters, numbers and dashes. Too short names get an ending."""
    name = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:16].strip("-")
    return name if len(name) >= 4 else f"{name or 'mc'}-{secrets.token_hex(3)}"


def _clean_friends_page(sent: dict, old: dict) -> dict:
    """The look of the friends page: "theme", "text" and "bg", the mark of the picture behind it."""
    look = dict(old)
    if sent.get("theme") in THEMES:  # "": the theme of this Cubby
        look["theme"] = sent["theme"]
    if "text" in sent:
        look["text"] = re.sub(r"\s+", " ", str(sent["text"] or "")).strip()[:120]
    if sent.get("bg") == "":
        look["bg"] = ""  # a new picture comes in through its own address, see routes/pictures.py
    return {key: value for key, value in look.items() if value}


def _clean_properties(sent) -> dict:
    if not isinstance(sent, dict):
        return {}
    cleaned = {}
    for name, value in sent.items():
        type_ = PROPERTY_TYPES.get(name)
        if type_ is None or value is None:
            continue
        if type_ == "switch":
            cleaned[name] = value.lower() in ("1", "true", "on", "yes") if isinstance(value, str) else bool(value)
        elif type_ == "number":
            try:
                cleaned[name] = _between(0, int(value), 1000)
            except (TypeError, ValueError):
                continue
        elif type_ == "text":
            cleaned[name] = re.sub(r"[\r\n]", " ", str(value))[:120]
        elif str(value) in type_:  # one of a list
            cleaned[name] = str(value)
    return cleaned
