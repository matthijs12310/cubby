"""Which mods a .jar has, and which other mods it needs. It is in the file itself, and often not on Modrinth."""

import json
import re
import tomllib
import zipfile
from io import BytesIO

FROM_THE_LOADER = {"minecraft", "java", "fabricloader", "fabric-loader", "neoforge", "forge", "mixinextras"}
PARTS_OF_FABRIC_API = re.compile(r"fabric|fabric-[a-z0-9-]+-v\d+|fabric-api-base")
MOD_ID = re.compile(r"[a-z0-9_-]{2,64}")


def read(file, loader: str) -> tuple[set[str], set[str]]:
    """The ids of the mods in this .jar, and the ids that it needs. `file` is a path or an open file, `loader` is
    "fabric" or "neoforge". Empty when it can't be read: then Minecraft tells what is wrong."""
    try:
        with zipfile.ZipFile(file) as jar:
            has, needs = (_fabric if loader == "fabric" else _neoforge)(jar)
            for name in jar.namelist():
                if name.startswith(("META-INF/jars/", "META-INF/jarjar/")) and name.endswith(".jar"):
                    has |= read(BytesIO(jar.read(name)), loader)[0]  # the loader already looks at what those need
    except Exception:
        return set(), set()
    needs = {"fabric-api" if PARTS_OF_FABRIC_API.fullmatch(id_) else id_ for id_ in needs - has}
    if "fabric-api-base" in has and "fabric-api" not in has and needs == {"fabric-api"}:
        needs = set()  # it brings the parts that it needs
    return has, {id_ for id_ in needs - has - FROM_THE_LOADER if MOD_ID.fullmatch(id_)}


def _fabric(jar: zipfile.ZipFile) -> tuple[set[str], set[str]]:
    info = json.loads(jar.read("fabric.mod.json").decode("utf-8", "replace"), strict=False)
    return {info["id"], *info.get("provides", [])}, set(info.get("depends", {}))


def _neoforge(jar: zipfile.ZipFile) -> tuple[set[str], set[str]]:
    if "META-INF/neoforge.mods.toml" not in jar.namelist():
        return set(), set()  # only a library
    info = tomllib.loads(jar.read("META-INF/neoforge.mods.toml").decode("utf-8", "replace"))
    needs = {
        need["modId"]
        for group in info.get("dependencies", {}).values()
        for need in group
        if need.get("type", "required") == "required" and need.get("side", "BOTH").upper() != "CLIENT"
    }
    return {mod["modId"] for mod in info.get("mods", [])}, needs
