"""Turns an uploaded world zip into a normal world backup (runs in the `mc_tool` Function).

Accepts: a backup made by this dashboard, a zipped singleplayer world folder, or a zipped server
folder (also with its own world name). The result has world/, world_nether/ and world_the_end/ at
the top, so the existing Restore button can use it.
"""

import gzip
import re
import shutil
import time
import zipfile
from pathlib import Path

MAX_UNPACKED = 30 * 1024**3
VERSION_RE = re.compile(rb"\x08\x00\x04Name\x00.([0-9][0-9A-Za-z.\- ]{1,20})")


class ImportProblem(Exception):
    pass


def _find_level(names: list[str]) -> str:
    """Folder of the main world ("" = the top of the zip)."""
    levels = [n for n in names if n.rsplit("/", 1)[-1] == "level.dat"]
    if not levels:
        raise ImportProblem("There is no Minecraft world in this zip (level.dat is missing).")
    # The highest one. In a server folder "world" goes before "world_nether".
    levels.sort(key=lambda n: (n.count("/"), n.rsplit("/", 2)[-2].endswith(("_nether", "_the_end")) if "/" in n else False, len(n)))
    return levels[0][: -len("level.dat")]


def _mapping(names: list[str], base: str, split: bool):
    """Old name -> new name, or None for files that do not belong to the world.

    Paper keeps the Nether and the End in their own folders (split), all others keep them inside the world.
    """
    if not base:
        return lambda n: f"world/{n}"
    parent, _, folder = base.rstrip("/").rpartition("/")
    parent = f"{parent}/" if parent else ""
    pairs = [(base, "world/"), (f"{parent}{folder}_nether/", "world_nether/"), (f"{parent}{folder}_the_end/", "world_the_end/")]
    if not split:
        pairs[1:] = [(f"{parent}{folder}_nether/DIM-1/", "world/DIM-1/"), (f"{parent}{folder}_the_end/DIM1/", "world/DIM1/")]

    def new_name(n: str):
        for old, new in pairs:
            if n.startswith(old):
                return new + n[len(old):]
        return None

    return new_name


def convert(src: Path, dest: Path, split: bool = True) -> dict:
    """Writes the backup to `dest`. Returns {"files", "version"}."""
    try:
        zin = zipfile.ZipFile(src)
    except zipfile.BadZipFile:
        raise ImportProblem("This is not a .zip file, or the upload is damaged.") from None
    with zin:
        infos = [i for i in zin.infolist() if not i.is_dir()]
        clean = {i: i.filename.replace("\\", "/").removeprefix("./") for i in infos}
        if any(n.startswith("/") or ".." in n.split("/") for n in clean.values()):
            raise ImportProblem("This zip has unsafe file names.")
        if any(i.flag_bits & 1 for i in infos):
            raise ImportProblem("This zip has a password. Make one without a password.")
        if sum(i.file_size for i in infos) > MAX_UNPACKED:
            raise ImportProblem("This world is larger than 30 GB.")
        names = list(clean.values())
        base = _find_level(names)
        if any(n.startswith(f"{base}db/") for n in names):
            raise ImportProblem("This is a Bedrock world. Only Java Edition worlds work here.")
        new_name = _mapping(names, base, split)
        level = next(i for i, n in clean.items() if n == f"{base}level.dat")
        raw = zin.read(level)
        try:
            m = VERSION_RE.search(gzip.decompress(raw))
        except Exception:
            m = None
        count = 0
        tmp = dest.with_name(dest.name + ".part")
        try:
            with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=1) as zout:
                for info, name in clean.items():
                    target = new_name(name)
                    if not target or target.endswith("/session.lock"):
                        continue
                    with zin.open(info) as a, zout.open(target, "w", force_zip64=True) as b:
                        shutil.copyfileobj(a, b, 1 << 20)
                    count += 1
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return {"files": count, "version": m.group(1).decode() if m else None}


def run(srv: Path, upload_id: str, count: int, reload, split: bool = True) -> dict:
    """Joins the `count` uploaded parts, converts them, and puts the result in backups/."""
    parts_dir = srv / f"import-{upload_id}"
    joined = Path("/tmp") / f"import-{upload_id}.zip"
    try:
        for _ in range(10):  # new files can take a moment to show up here
            parts = sorted(parts_dir.glob("part-*"))
            if len(parts) == count:
                break
            time.sleep(1.5)
            reload()
        else:
            return {"ok": False, "error": "A part of the upload is missing. Try again."}
        with open(joined, "wb") as out:
            for p in parts:
                with open(p, "rb") as f:
                    shutil.copyfileobj(f, out, 1 << 20)
        bdir = srv / "backups"
        bdir.mkdir(parents=True, exist_ok=True)
        name = time.strftime("%Y-%m-%d_%H-%M-%S") + "_import.zip"
        return {"ok": True, "name": name, **convert(joined, bdir / name, split)}
    except ImportProblem as e:
        return {"ok": False, "error": str(e)}
    except (zipfile.BadZipFile, NotImplementedError, EOFError) as e:
        return {"ok": False, "error": f"The zip can't be read: {str(e)[:120]}"}
    finally:
        joined.unlink(missing_ok=True)
        shutil.rmtree(parts_dir, ignore_errors=True)
        for old in srv.glob("import-*"):  # uploads that were never finished
            if time.time() - old.stat().st_mtime > 6 * 3600:
                shutil.rmtree(old, ignore_errors=True)
