"""The mods of tModLoader (Terraria). They come from the Steam Workshop, and that needs no Steam account.

At each start the server's machine gets the newest version of each mod that works on this tModLoader. Players have the
newest too, because Steam updates theirs. mc_host.supervisor_code() sends this file along. Standard library only.
"""

import json
import re
import shutil
import subprocess
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

import software

APP = "1281930"  # tModLoader on Steam
DETAILS = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"
# github.com/SteamRE/DepotDownloader. Steam's own program (steamcmd) needs 32-bit files that our machine does not have.
DOWNLOADER = "https://github.com/SteamRE/DepotDownloader/releases/download/DepotDownloader_3.4.0/DepotDownloader-linux-x64.zip"
WORK = Path("/tmp/workshop")
FILE_RE = re.compile(r"(?:(\d{4}\.\d{1,2})/)?([A-Za-z0-9_]+\.tmod)")  # "2025.12/CalamityMod.tmod": for tModLoader 2025.12 and newer
OURS = "cubby.json"  # in the folder with mods: {id: {"file", "updated", "folder"}}


def details(ids: list[str]) -> dict[str, dict]:
    """What Steam knows about these mods. A mod that is gone is not in it."""
    form = {"itemcount": len(ids), **{f"publishedfileids[{n}]": id_ for n, id_ in enumerate(ids)}}
    request = urllib.request.Request(DETAILS, urllib.parse.urlencode(form).encode(), headers={"User-Agent": software.UA})
    with urllib.request.urlopen(request, timeout=30) as answer:
        found = json.loads(answer.read())["response"].get("publishedfiledetails") or []
    return {mod["publishedfileid"]: mod for mod in found if mod.get("result") == 1 and str(mod.get("consumer_app_id")) == APP}


def _saved(folder: Path) -> dict:
    try:
        return json.loads((folder / OURS).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def get_mods(folder: Path, ids: list[str], version: str, saved: Path, download, log, on_step) -> None:
    """Makes the folder right: these mods, and the .tmod files that you put there yourself.
    `saved` is a folder on the Volume for the downloader. `on_step(name, part)` tells how far it is."""
    folder.mkdir(parents=True, exist_ok=True)
    have = _saved(folder)
    for id_ in [id_ for id_ in have if id_ not in ids]:
        (folder / have.pop(id_)["file"]).unlink(missing_ok=True)
    try:
        known = details(ids) if ids else {}
    except Exception as error:
        if any(id_ not in have for id_ in ids):
            raise RuntimeError("Steam is not answering, so the mods can't be downloaded. Try again.") from error
        log(f"[manager] Steam is not answering ({error}). Using the mods from the last time.")
        ids = []

    month = ".".join(version.split(".")[:2])
    for number, id_ in enumerate(ids):
        old, mod = have.get(id_), known.get(id_)
        is_there = bool(old) and (folder / old["file"]).exists()
        if is_there and (not mod or (old["updated"], old["for"]) == (mod["time_updated"], month)):
            continue
        name = mod["title"] if mod else id_
        on_step(name, number / len(ids))
        log(f"[manager] Downloading the mod {name}")
        try:
            if not mod:
                raise RuntimeError(f"The mod {id_} is not on Steam any more. Delete it in the Mods tab.")
            file = _download(id_, name, month, folder, saved, download)
        except Exception as error:
            if not is_there:
                raise
            log(f"[manager] {error} Using the version from the last time.")
            continue
        if old and old["file"] != file:
            (folder / old["file"]).unlink(missing_ok=True)
        have[id_] = {"file": file, "updated": mod["time_updated"], "for": month}
        (folder / OURS).write_text(json.dumps(have), encoding="utf-8")
    (folder / OURS).write_text(json.dumps(have), encoding="utf-8")
    (folder / "enabled.json").write_text(json.dumps(sorted(path.stem for path in folder.glob("*.tmod"))), encoding="utf-8")


def _download(id_: str, name: str, month: str, folder: Path, saved: Path, download) -> str:
    """Puts the newest file for this tModLoader in the folder, and gives its name."""
    program = WORK / "DepotDownloader"
    if not program.exists():
        package = saved / f"workshop-{DOWNLOADER.split('_')[-1].split('/')[0]}.zip"
        if not package.exists():
            download(DOWNLOADER, package)
        with zipfile.ZipFile(package) as z:
            z.extractall(WORK)
        program.chmod(0o755)

    place = WORK / id_
    shutil.rmtree(place, ignore_errors=True)
    _run(program, id_, place, "-manifest-only")
    listed = [found for path in place.glob("manifest_*.txt") for line in path.read_text(encoding="utf-8").splitlines()
              if line.strip() and (found := FILE_RE.fullmatch(line.split()[-1]))]
    fitting = [found for found in listed if software.vtuple(found[1] or "0") <= software.vtuple(month)]
    if not fitting:
        raise RuntimeError(f"{name} has no version for this tModLoader." if listed else f"The download of {name} did not work. Try again.")
    best = max(fitting, key=lambda found: software.vtuple(found[1] or "0"))
    (place / "files.txt").write_text(best[0])
    _run(program, id_, place, "-filelist", str(place / "files.txt"))
    file = place / best[0]
    if not file.exists():
        raise RuntimeError(f"The download of {name} did not work. Try again.")
    unfinished = folder / f"{best[2]}.part"
    shutil.copyfile(file, unfinished)  # /tmp and the Volume are two disks
    unfinished.replace(folder / best[2])
    shutil.rmtree(place, ignore_errors=True)
    return best[2]


def _run(program: Path, id_: str, place: Path, *more: str) -> None:
    """The caller looks if the files are there."""
    subprocess.run([str(program), "-app", APP, "-pubfile", id_, "-dir", str(place), *more], cwd=WORK, timeout=600,
                   env={"HOME": str(WORK), "DOTNET_SYSTEM_GLOBALIZATION_INVARIANT": "1"}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
