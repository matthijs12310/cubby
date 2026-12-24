"""Plugin and mod search and download from Modrinth (public API, no account needed)."""

import asyncio
import hashlib
import json
import re
import time

from . import software

API = "https://api.modrinth.com/v2"
CDN = "https://cdn.modrinth.com/"
UA = software.UA
MAX_JAR = 64 * 1024 * 1024
PROJECT_RE = re.compile(r"[A-Za-z0-9_-]{2,64}")

_latest: dict[str, tuple[float, str]] = {}  # kind -> (when we looked, version)


class PluginError(Exception):
    pass


async def _get(client, path: str, **params):
    r = await client.get(API + path, params={k: v if isinstance(v, str) else json.dumps(v) for k, v in params.items()})
    if r.status_code == 404:
        raise PluginError("Plugin not found on Modrinth.")
    if r.status_code != 200:
        raise PluginError(f"Modrinth answered HTTP {r.status_code}. Try again.")
    return r.json()


def client():
    import httpx

    return httpx.AsyncClient(timeout=20, headers={"User-Agent": UA}, follow_redirects=False)


def latest_known(kind: str) -> dict:
    at, version = _latest.get(kind, (0.0, ""))
    return {"version": version, "fresh": time.time() - at < 1800}


async def latest(kind: str) -> str:
    """The version that "Latest" means: the newest one with a stable build."""
    known = latest_known(kind)
    if known["fresh"]:
        return known["version"]
    version = await asyncio.to_thread(software.latest, kind)
    _latest[kind] = (time.time(), version)
    return version


async def search(c, query: str, mc: str, kind: str = "paper") -> list[dict]:
    k = software.KINDS[kind]
    mods = k["folder"] == "mods"
    r = await _get(c, "/search", query=query[:80], limit="20", index="relevance" if query else "downloads",
                   facets=[[f"project_type:{'mod' if mods else 'plugin'}"], [f"categories:{x}" for x in k["loaders"]], [f"versions:{mc}"],
                           *([["server_side:required", "server_side:optional"]] if mods else [])])
    return [{"id": h["project_id"], "slug": h["slug"], "title": h["title"], "about": h["description"][:200],
             "author": h.get("author") or "", "downloads": h["downloads"]} for h in r["hits"]]


async def best_version(c, project: str, mc: str, kind: str = "paper") -> dict | None:
    """Newest version for this Minecraft version; a release goes before a beta or alpha."""
    if not PROJECT_RE.fullmatch(project):
        raise PluginError("Bad plugin id")
    versions = await _get(c, f"/project/{project}/version", loaders=software.KINDS[kind]["loaders"], game_versions=[mc])
    for kind in ("release", "beta", "alpha"):
        for v in versions:
            if v["version_type"] == kind and v["files"]:
                return v
    return None


async def plan(c, project: str, mc: str, have: set[str], kind: str = "paper") -> list[dict]:
    """The plugin and the plugins that it needs and that are not installed yet."""
    todo, seen, out = [project], set(), []
    while todo and len(out) < 10:
        pid = todo.pop(0)
        if pid in seen:
            continue
        seen.add(pid)
        info = await _get(c, f"/project/{pid}")
        v = await best_version(c, pid, mc, kind)
        if not v:
            raise PluginError(f"{info['title']} has no version for {software.KINDS[kind]['name']} {mc}.")
        seen.add(info["id"])
        f = next((x for x in v["files"] if x.get("primary")), v["files"][0])
        out.append({"id": info["id"], "slug": info["slug"], "title": info["title"], "version_id": v["id"],
                    "version": v["version_number"], "file": re.sub(r"[^A-Za-z0-9._+-]", "_", f["filename"])[-100:].lstrip("._-+"),
                    "url": f["url"], "sha512": f["hashes"]["sha512"], "size": f["size"]})
        for d in v.get("dependencies") or []:
            if d.get("dependency_type") == "required" and d.get("project_id") and d["project_id"] not in have:
                todo.append(d["project_id"])
    return out


async def find_mod(c, mod_id: str, mc: str, kind: str) -> dict | None:
    """The project of a mod, by the id that is in its file. On Modrinth its address is nearly always the same."""
    for slug in dict.fromkeys((mod_id, mod_id.replace("_", "-"))):
        try:
            project = await _get(c, f"/project/{slug}")
            if project["project_type"] == "mod" and await best_version(c, project["id"], mc, kind):
                return project
        except PluginError:
            pass
    return None


async def download(c, item: dict, dest) -> None:
    """Writes the checked .jar to the open file `dest`."""
    if not item["url"].startswith(CDN) or not item["file"].lower().endswith(".jar"):
        raise PluginError(f"{item['title']} is not a normal plugin file.")
    if item["size"] > MAX_JAR:
        raise PluginError(f"{item['title']} is larger than 64 MB.")
    h, size = hashlib.sha512(), 0
    async with c.stream("GET", item["url"]) as r:
        if r.status_code != 200:
            raise PluginError(f"Download failed (HTTP {r.status_code}).")
        async for chunk in r.aiter_bytes():
            size += len(chunk)
            if size > MAX_JAR:
                raise PluginError(f"{item['title']} is larger than 64 MB.")
            h.update(chunk)
            dest.write(chunk)
    dest.flush()
    if h.hexdigest() != item["sha512"]:
        raise PluginError(f"The download of {item['title']} is damaged. Try again.")
