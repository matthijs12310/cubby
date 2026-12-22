"""Puts the listener of "join to start" (railway/main.py) on your own Railway account.

You paste a Railway token once. After that, one button makes for a server: a service that runs the listener, the secret
link it needs, an address for players, and the setting that lets it sleep. All services are in one project.
The API: https://docs.railway.com/reference/public-api
"""

import asyncio
import base64
import re
import time
import zlib
from pathlib import Path

import httpx

from .errors import ApiError

API = "https://backboard.railway.com/graphql/v2"
LISTENER = Path(__file__).resolve().parent.parent / "railway" / "main.py"
IMAGE = "python:3.13-alpine"
# The program itself is in a setting of the service. So there is nothing to build, and it is always the one of this Cubby.
START = "python -uc \"import base64, os, zlib; exec(zlib.decompress(base64.b64decode(os.environ['LISTENER'])))\""
MINECRAFT_PORT = 25565
WAIT_SECONDS = 75

CHECK_KEY = "query { apiToken { workspaces { id name } } }"
FIND_PROJECT = "query ($id: String!) { project(id: $id) { id deletedAt } }"
MAKE_PROJECT = """mutation ($input: ProjectCreateInput!) {
  projectCreate(input: $input) { id environments { edges { node { id } } } } }"""
FIND_SERVICES = "query ($id: String!) { project(id: $id) { services { edges { node { id } } } } }"
MAKE_SERVICE = "mutation ($input: ServiceCreateInput!) { serviceCreate(input: $input) { id } }"
SET_VARIABLES = "mutation ($input: VariableCollectionUpsertInput!) { variableCollectionUpsert(input: $input) }"
CHANGE_SERVICE = """mutation ($service: String!, $environment: String!, $input: ServiceInstanceUpdateInput!) {
  serviceInstanceUpdate(serviceId: $service, environmentId: $environment, input: $input) }"""
FIND_ADDRESS = """query ($service: String!, $environment: String!) {
  tcpProxies(serviceId: $service, environmentId: $environment) { domain proxyPort applicationPort } }"""
MAKE_ADDRESS = "mutation ($input: TCPProxyCreateInput!) { tcpProxyCreate(input: $input) { domain proxyPort } }"
START_SERVICE = """mutation ($service: String!, $environment: String!) {
  serviceInstanceDeployV2(serviceId: $service, environmentId: $environment) }"""
FIND_START = "query ($id: String!) { deployment(id: $id) { status } }"
DELETE_SERVICE = "mutation ($id: String!) { serviceDelete(id: $id) }"


class BadKey(Exception):
    pass


class Railway:
    """What is saved in the Dict as "railway": {key, workspace, project, environment}."""

    def __init__(self, cubby):
        self.cubby = cubby
        self._lock = asyncio.Lock()  # two servers at once would make two projects

    async def is_connected(self) -> bool:
        return bool((await self.cubby.read("railway", {})).get("key"))

    async def forget_key(self) -> None:
        """The services stay on Railway. They work without the key."""
        await self.cubby.state.put("railway", {**await self.cubby.read("railway", {}), "key": ""})

    async def put_listener(self, server_id: str, config: dict, gate_url: str, new_key: str = "") -> dict:
        """Makes the listener of this server, or repairs it. Gives what to save in the config."""
        async with self._lock:
            try:
                account = await self._account(new_key)
                key = account["key"]
                account = await self._project(account)
                service = await self._service(account, server_id, config.get("gate_service"))
                place = {"service": service, "environment": account["environment"]}
                try:
                    await _ask(key, SET_VARIABLES, input={
                        "projectId": account["project"], "environmentId": account["environment"], "serviceId": service,
                        "variables": {"GATE_URL": gate_url, "LISTENER": _packed_listener()}, "skipDeploys": True})
                    await _ask(key, CHANGE_SERVICE, **place, input={
                        "source": {"image": IMAGE}, "startCommand": START, "sleepApplication": True})
                    address = await self._address(key, place)
                    await self._start(key, place)
                except BaseException:
                    if service != config.get("gate_service"):  # nothing that is half done stays on Railway
                        self.cubby.in_background(self._delete(key, service))
                    raise
            except BadKey as error:
                await self.forget_key()
                raise ApiError("Railway does not accept this token. Make a new one.") from error
            except httpx.HTTPError as error:
                raise ApiError(f"Railway is not answering ({type(error).__name__}). Try again.", 502) from error
        return {"gate_service": service, "gate_address": address}

    async def remove_listener(self, config: dict) -> None:
        """Only the service that Cubby made."""
        key = (await self.cubby.read("railway", {})).get("key")
        if key and config.get("gate_service"):
            await self._delete(key, config["gate_service"])

    # ---- the steps

    async def _account(self, new_key: str) -> dict:
        saved = await self.cubby.read("railway", {})
        if not new_key:
            if not saved.get("key"):
                raise BadKey
            return saved
        workspaces = (await _ask(new_key, CHECK_KEY))["apiToken"]["workspaces"]
        if not workspaces:
            raise BadKey
        workspace = workspaces[0]["id"]
        account = {**(saved if saved.get("workspace") == workspace else {}), "key": new_key, "workspace": workspace}
        await self.cubby.state.put("railway", account)
        return account

    async def _project(self, account: dict) -> dict:
        if account.get("project"):
            try:
                found = (await _ask(account["key"], FIND_PROJECT, id=account["project"]))["project"]
                if not found["deletedAt"]:
                    return account
            except ApiError:
                pass  # you deleted it on Railway
        made = (await _ask(account["key"], MAKE_PROJECT, input={"name": "cubby", "workspaceId": account["workspace"]}))["projectCreate"]
        account = {**account, "project": made["id"], "environment": made["environments"]["edges"][0]["node"]["id"]}
        await self.cubby.state.put("railway", account)
        return account

    async def _service(self, account: dict, server_id: str, old: str | None) -> str:
        if old:
            services = (await _ask(account["key"], FIND_SERVICES, id=account["project"]))["project"]["services"]["edges"]
            if any(service["node"]["id"] == old for service in services):
                return old
        made = await _ask(account["key"], MAKE_SERVICE, input={
            "projectId": account["project"], "environmentId": account["environment"], "name": server_id})
        return made["serviceCreate"]["id"]

    async def _address(self, key: str, place: dict) -> str:
        found = [proxy for proxy in (await _ask(key, FIND_ADDRESS, **place))["tcpProxies"] if proxy["applicationPort"] == MINECRAFT_PORT]
        proxy = found[0] if found else (await _ask(key, MAKE_ADDRESS, input={
            "serviceId": place["service"], "environmentId": place["environment"], "applicationPort": MINECRAFT_PORT}))["tcpProxyCreate"]
        return f"{proxy['domain']}:{proxy['proxyPort']}"

    async def _start(self, key: str, place: dict) -> None:
        start = (await _ask(key, START_SERVICE, **place))["serviceInstanceDeployV2"]
        end = time.time() + WAIT_SECONDS
        while time.time() < end:
            status = (await _ask(key, FIND_START, id=start))["deployment"]["status"]
            if status in ("SUCCESS", "SLEEPING"):
                return
            if status in ("FAILED", "CRASHED", "REMOVED", "SKIPPED"):
                raise ApiError("Railway could not start it. Look on railway.com what is wrong, then try again.", 502)
            if status == "NEEDS_APPROVAL":
                raise ApiError("Railway wants you to approve it on railway.com first. Then try again.", 502)
            await asyncio.sleep(2)
        raise ApiError("Railway is slow now. Try again in a minute.", 504)

    async def _delete(self, key: str, service: str) -> None:
        try:
            await _ask(key, DELETE_SERVICE, id=service)
        except (ApiError, BadKey, httpx.HTTPError) as error:
            print(f"[mc] the Railway service is not deleted: {error!r}", flush=True)


def _packed_listener() -> str:
    return base64.b64encode(zlib.compress(LISTENER.read_bytes(), 9)).decode()


async def _ask(key: str, question: str, **variables) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        answer = await client.post(API, json={"query": question, "variables": variables}, headers={"Authorization": f"Bearer {key}"})
    try:
        body = answer.json()
    except ValueError:
        raise ApiError(f"Railway gave no good answer ({answer.status_code}). Try again.", 502) from None
    if body.get("errors"):
        problem = str(body["errors"][0].get("message") or "unknown problem")
        if answer.status_code == 401 or re.search(r"not authorized|unauthorized|invalid token", problem, re.I):
            raise BadKey(problem)
        raise ApiError(f"Railway says: {problem[:200]}", 502)
    return body["data"]
