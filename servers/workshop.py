"""Search for tModLoader mods on the Steam Workshop, for the dashboard. No Steam account or key is needed."""

import asyncio
import re
import time

from . import plugins

BROWSE = "https://steamcommunity.com/workshop/browse/"
PAGE = "https://steamcommunity.com/sharedfiles/filedetails/"
DETAILS = "https://api.steampowered.com/ISteamRemoteStorage/GetPublishedFileDetails/v1/"
APP = 1281930
ID_RE = re.compile(r"\d{6,12}")
MOST_MODS = 60


TRY_AGAIN_AFTER = (1, 3, 6)  # seconds, when Steam says that we ask too much
REMEMBER_SECONDS = 600
_searches: dict[str, tuple[float, list[dict]]] = {}  # text -> (when, what was found)


async def _ask(client, method: str, url: str, **more):
    for wait in (*TRY_AGAIN_AFTER, None):
        answer = await client.request(method, url, headers={"Accept-Language": "en"}, **more)  # without a language Steam refuses
        if answer.status_code == 200:
            return answer
        if answer.status_code != 429:
            raise plugins.PluginError(f"Steam answered HTTP {answer.status_code}. Try again.")
        if wait:
            await asyncio.sleep(wait)
    raise plugins.PluginError("Steam is busy. Try again in a minute.")


async def _page(client, url: str, **params) -> str:
    return (await _ask(client, "GET", url, params=params)).text


async def details(client, ids: list[str]) -> list[dict]:
    """In the same order. Without the ones that are gone, or are not a mod for tModLoader."""
    if not ids:
        return []
    answer = await _ask(client, "POST", DETAILS, data={"itemcount": len(ids), **{f"publishedfileids[{n}]": id_ for n, id_ in enumerate(ids)}})
    found = answer.json()["response"].get("publishedfiledetails") or []
    return [mod for mod in found if mod.get("result") == 1 and mod.get("consumer_app_id") == APP]


def _about(text: str) -> str:
    text = re.sub(r"https?://\S+", "", re.sub(r"\[/?[^\]]{1,200}\]", " ", text))
    return re.sub(r"\s+", " ", text).strip()[:200]


def _runs_on_a_server(mod: dict) -> bool:
    return "client" not in {tag["tag"].lower() for tag in mod.get("tags") or []}


async def search(client, text: str) -> list[dict]:
    when, known = _searches.get(text.lower(), (0.0, []))
    if time.time() - when < REMEMBER_SECONDS:
        return known
    sort = {"searchtext": text[:80], "browsesort": "textsearch"} if text else {"browsesort": "totaluniquesubscribers"}
    html = await _page(client, BROWSE, appid=APP, section="readytouseitems", **{"requiredtags[]": "1.4.4"}, **sort)
    ids = list(dict.fromkeys(re.findall(r"filedetails/\?id=(\d+)", html)))[:30]
    found = [{"id": mod["publishedfileid"], "slug": mod["publishedfileid"], "title": mod["title"], "about": _about(mod.get("description") or ""),
             "downloads": mod.get("lifetime_subscriptions") or 0} for mod in await details(client, ids) if _runs_on_a_server(mod)]
    if len(_searches) > 200:
        _searches.clear()
    _searches[text.lower()] = (time.time(), found)
    return found


async def _needs(client, id_: str) -> list[str]:
    html = await _page(client, PAGE, id=id_)
    part = html.partition('id="RequiredItems"')[2].partition("<!-- created by -->")[0]
    return re.findall(r"filedetails/\?id=(\d+)", part)


async def plan(client, id_: str, have: set[str]) -> list[dict]:
    """The mod, and the mods that it needs and that are not there yet."""
    if not ID_RE.fullmatch(id_):
        raise plugins.PluginError("Bad mod id")
    found: dict[str, dict] = {}
    todo = [id_]
    while todo and len(found) < 15:
        mods = await details(client, todo)
        if not found and not mods:
            raise plugins.PluginError("This mod is not on Steam any more.")
        found.update({mod["publishedfileid"]: mod for mod in mods})
        needed = await asyncio.gather(*[_needs(client, mod["publishedfileid"]) for mod in mods])
        todo = [one for one in dict.fromkeys(sum(needed, [])) if one not in found and one not in have]
    return [{"id": one, "slug": one, "title": mod["title"]} for one, mod in found.items()]
