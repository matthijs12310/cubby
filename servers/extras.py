"""The plugins and mods that Cubby itself adds to a server, for the Plugins page: it must show everything that runs.

They are not in the folder of the server, so the owner would not see them. This reads them from the command that starts the
server, so it is what the server really loads. mc_host.supervisor_code() sends this file along. Standard library only.
"""

import json
import os
import re
import zipfile
from pathlib import Path

FILE = ".cubby-extras.json"  # in the folder of the server: those of the last start, for when it is off
ADD_PLUGIN, ADD_MODS = "--add-plugin=", "-Dfabric.addMods="


def of(command: list[str], server: Path, own: str) -> list[dict]:
    """[{"id": how it calls itself, "version"}]. `own`: how the names of our files start in the plugins folder, where they
    are for an old Minecraft."""
    jars = []
    for option in command:
        if option.startswith(ADD_PLUGIN):
            jars.append(Path(option.removeprefix(ADD_PLUGIN)))
        elif option.startswith(ADD_MODS):
            jars += [Path(jar) for jar in option.removeprefix(ADD_MODS).split(os.pathsep) if jar]
    jars += sorted((server / "plugins").glob(f"{own}*.jar"))
    return [_about(jar) for jar in jars]


def save(found: list[dict], server: Path) -> None:
    (server / FILE).write_text(json.dumps(found), encoding="utf-8")


def _about(jar: Path) -> dict:
    try:
        with zipfile.ZipFile(jar) as z:
            if "plugin.yml" in z.namelist():
                text = z.read("plugin.yml").decode("utf-8", "replace")
                name, version = (re.search(rf"(?m)^{key}:[ \t]*[\"']?([^\"'\r\n]+)", text) for key in ("name", "version"))
                return {"id": name[1].strip().lower(), "version": version[1].strip() if version else ""}
            mod = json.loads(z.read("fabric.mod.json").decode("utf-8", "replace"), strict=False)
            return {"id": mod["id"].lower(), "version": str(mod.get("version") or "")}
    except Exception:
        return {"id": jar.stem.lower(), "version": ""}  # better its file name than nothing
