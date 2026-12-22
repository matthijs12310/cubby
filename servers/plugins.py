"""Plugin search and download from Modrinth (public API, no account needed)."""

import hashlib
import json
import re
import time

API = "https://api.modrinth.com/v2"
CDN = "https://cdn.modrinth.com/"
UA = "modal-cloud-gaming (minecraft manager)"
LOADERS = ["paper", "spigot", "bukkit"]  # what a Paper server can load
MAX_JAR = 64 * 1024 * 1024
PROJECT_RE = re.compile(r"[A-Za-z0-9_-]{2,64}")
PAPER_API = "https://fill.papermc.io/v3/projects/paper"

_latest = {"at": 0.0, "version": ""}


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


def latest_known() -> dict:
    return {"version": _latest["version"], "fresh": bool(_latest["version"]) and time.time() - _latest["at"] < 1800}


async def latest_paper(c) -> str:
    """The version that "Latest" means: the newest one with a stable Paper build."""
    if time.time() - _latest["at"] < 1800 and _latest["version"]:
        return _latest["version"]
    groups = (await c.get(PAPER_API)).json()["versions"]
    versions = [v for g in groups.values() for v in g if re.fullmatch(r"[0-9.]+", v)]
    found = versions[0]
    for v in versions[:8]:
        builds = (await c.get(f"{PAPER_API}/versions/{v}/builds")).json()
        if any(b.get("channel") == "STABLE" for b in builds):
            found = v
            break
    _latest.update(at=time.time(), version=found)
    return found


async def search(c, query: str, mc: str) -> list[dict]:
    r = await _get(c, "/search", query=query[:80], limit="20", index="relevance" if query else "downloads",
                   facets=[["project_type:plugin"], [f"categories:{x}" for x in LOADERS], [f"versions:{mc}"]])
    return [{"id": h["project_id"], "slug": h["slug"], "title": h["title"], "about": h["description"][:200],
             "author": h.get("author") or "", "downloads": h["downloads"]} for h in r["hits"]]


async def best_version(c, project: str, mc: str) -> dict | None:
    """Newest version for this Minecraft version; a release goes before a beta or alpha."""
    if not PROJECT_RE.fullmatch(project):
        raise PluginError("Bad plugin id")
    versions = await _get(c, f"/project/{project}/version", loaders=LOADERS, game_versions=[mc])
    for kind in ("release", "beta", "alpha"):
        for v in versions:
            if v["version_type"] == kind and v["files"]:
                return v
    return None


async def plan(c, project: str, mc: str, have: set[str]) -> list[dict]:
    """The plugin and the plugins that it needs and that are not installed yet."""
    todo, seen, out = [project], set(), []
    while todo and len(out) < 10:
        pid = todo.pop(0)
        if pid in seen:
            continue
        seen.add(pid)
        info = await _get(c, f"/project/{pid}")
        v = await best_version(c, pid, mc)
        if not v:
            raise PluginError(f"{info['title']} has no version for Minecraft {mc}.")
        seen.add(info["id"])
        f = next((x for x in v["files"] if x.get("primary")), v["files"][0])
        out.append({"id": info["id"], "slug": info["slug"], "title": info["title"], "version_id": v["id"],
                    "version": v["version_number"], "file": re.sub(r"[^A-Za-z0-9._+-]", "_", f["filename"])[-100:].lstrip("._-+"),
                    "url": f["url"], "sha512": f["hashes"]["sha512"], "size": f["size"]})
        for d in v.get("dependencies") or []:
            if d.get("dependency_type") == "required" and d.get("project_id") and d["project_id"] not in have:
                todo.append(d["project_id"])
    return out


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
