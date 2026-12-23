"""Puts the listener of "join to start" (railway/main.py) on your own Railway account.

You log in with Railway once (OAuth). Every Cubby has its own web address, so every Cubby makes its own login app there.
After that, one button makes for a server: a service that runs the listener, the secret link it needs, an address for
players, and the setting that lets it sleep. All services are in one project.
The API: https://docs.railway.com/reference/public-api, the login: https://docs.railway.com/integrations/oauth
"""

import asyncio
import base64
import hashlib
import re
import secrets
import time
import zlib
from pathlib import Path
from urllib.parse import urlencode

import httpx

from .errors import ApiError

RAILWAY = "https://backboard.railway.com"
API = RAILWAY + "/graphql/v2"
LOGIN_BACK = "/api/railway/done"  # Railway sends you back to this page
LOGIN_SECONDS = 15 * 60
RIGHTS = "openid email profile offline_access workspace:member"  # the workspace can't be read without email and profile
LISTENER = Path(__file__).resolve().parent.parent / "railway" / "main.py"
LISTENER_VERSION = int(re.search(r"(?m)^VERSION = (\d+)", LISTENER.read_text(encoding="utf-8"))[1])
IMAGE = "python:3.13-alpine"
# The program itself is in a setting of the service. So there is nothing to build, and it is always the one of this Cubby.
START = "python -uc \"import base64, os, zlib; exec(zlib.decompress(base64.b64decode(os.environ['LISTENER'])))\""
MINECRAFT_PORT = 25565
WAIT_SECONDS = 75
LOOK_SECONDS = 120  # Railway answers only 100 questions per hour on the Free plan
PLAN_SECONDS = 30 * 60
PLACES = {"FREE": 3, "TRIAL": 5, "HOBBY": 50, "PRO": 100}  # services in a project: https://docs.railway.com/pricing/plans
SHOWN_AS = {"SUCCESS": "awake", "SLEEPING": "asleep", "BUILDING": "starting", "DEPLOYING": "starting", "INITIALIZING": "starting",
            "QUEUED": "starting", "WAITING": "starting"}  # all others: "stopped"

FIND_WORKSPACES = "query { me { workspaces { id name } } }"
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
FIND_ALL = """query ($id: String!) { environment(id: $id) {
  serviceInstances { edges { node { serviceId deletedAt latestDeployment { status } } } } } }"""
FIND_TRIAL = "query ($id: String!) { project(id: $id) { workspace { customer { isTrialing } } } }"
FIND_PLAN = "query ($id: String!) { project(id: $id) { workspace { plan } } }"
DELETE_SERVICE = "mutation ($id: String!) { serviceDelete(id: $id) }"


class BadKey(Exception):
    pass


class NotFound(ApiError):
    pass


class Railway:
    """What is saved in the Dict:

    railway        {workspace, project, environment}, and the login {client, back, access, until, refresh}.
                   Before 0.25.0 you pasted a token: then it has {key}.
    railway_login  your last login: {step, problem, link, client, back, state, proof, until}. The step is "approve" (you
                   are on Railway), "saving", "done" or "failed".
    """

    def __init__(self, cubby):
        self.cubby = cubby
        self.lock = asyncio.Lock()  # for put_listener: two servers at once would make two projects
        self._login_lock = asyncio.Lock()  # an old refresh token ends the whole login
        self._look_lock = asyncio.Lock()
        self._seen: dict = {}  # the last answer of look()
        self._look_again_at = 0.0
        self._plan, self._plan_until = "", 0.0

    async def log_out(self) -> None:
        """The services stay on Railway. They work without the login."""
        await self._save(access="", refresh="", key="", client="", back="")
        self._seen, self._plan_until = {}, 0

    # ---- log in

    async def start_login(self, origin: str) -> str:
        """Gives the page of Railway where you approve it. `origin` is the web address you use Cubby on."""
        back = origin + LOGIN_BACK
        saved = await self.cubby.state.get("railway", {})
        client = saved.get("client") if saved.get("back") == back else await _make_client(back)
        state, proof = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest()).rstrip(b"=").decode()
        link = f"{RAILWAY}/oauth/auth?" + urlencode({
            "response_type": "code", "client_id": client, "redirect_uri": back, "scope": RIGHTS, "state": state,
            "prompt": "consent", "code_challenge": challenge, "code_challenge_method": "S256"})
        await self.cubby.state.put("railway_login", {
            "step": "approve", "link": link, "client": client, "back": back, "state": state, "proof": proof,
            "until": time.time() + LOGIN_SECONDS})
        return link

    async def login_status(self) -> dict:
        """For the page. Never a problem that is not there: when the Dict does not answer, this fails instead."""
        login = await self.cubby.state.get("railway_login") or {}
        account = await self.cubby.state.get("railway", {})  # after the login: it is saved before the login is "done"
        step = login.get("step", "approve") if login and time.time() < login["until"] else ""
        return {
            "connected": bool(account.get("refresh") or account.get("key")),
            "waiting": step in ("approve", "saving"),
            "link": login.get("link", "") if step == "approve" else "",
            "problem": login.get("problem", "") if step == "failed" else "",
        }

    async def cancel_login(self) -> None:
        await self.cubby.state.pop("railway_login")

    async def refuse_login(self, state: str, reason: str) -> str:
        """You did not approve it. Gives the text to show."""
        login = await self._login_of(state)
        if reason == "access_denied":
            problem = "You did not approve it on Railway."
        else:
            problem = f"Railway stopped the login ({re.sub(r'[^a-z_]', '', reason)[:40] or 'no reason'}). Try again."
        await self._login_step(login, "failed", problem)
        return problem

    async def finish_login(self, state: str, code: str) -> None:
        """You approved it, and Railway sent you back with a code."""
        login = await self._login_of(state)
        if login.get("step") in ("saving", "done"):
            return  # the page was loaded again. A code works one time
        await self._login_step(login, "saving")
        try:
            await self._save_login(login, code)
        except Exception as error:
            problem = error.message if isinstance(error, ApiError) else f"It did not work ({type(error).__name__}). Try again."
            await self._login_step(login, "failed", problem)
            raise ApiError(problem, 502) from error
        await self._login_step(login, "done")

    async def _login_of(self, state: str) -> dict:
        login = await self.cubby.state.get("railway_login") or {}
        if not login or time.time() > login["until"] or not secrets.compare_digest(state.encode(), login["state"].encode()):
            raise ApiError("This login is too old. Try again in Cubby.")
        return login

    async def _login_step(self, login: dict, step: str, problem: str = "") -> None:
        await self.cubby.state.put("railway_login", {**login, "step": step, "problem": problem})

    async def _save_login(self, login: dict, code: str) -> None:
        try:
            tokens = await _get_tokens(grant_type="authorization_code", code=code, redirect_uri=login["back"],
                                       client_id=login["client"], code_verifier=login["proof"])
            workspaces = (await _ask(tokens["access"], FIND_WORKSPACES))["me"]["workspaces"]
        except BadKey as error:
            raise ApiError(f"Railway did not accept the login ({error}). Try again.", 502) from error
        except httpx.HTTPError as error:
            raise ApiError(f"Railway is not answering ({type(error).__name__}). Try again.", 502) from error
        if not tokens.get("refresh"):
            raise ApiError("Railway gave a login that ends in an hour. Try again.", 502)
        if not workspaces:
            raise ApiError("Pick a workspace on the page of Railway. Try again.")
        workspace = workspaces[0]["id"]
        saved = await self.cubby.state.get("railway", {})
        if saved.get("workspace") != workspace:
            saved = {}  # its project is in another workspace
        await self.cubby.state.put("railway", {
            **saved, **tokens, "key": "", "client": login["client"], "back": login["back"], "workspace": workspace})
        self.look_again()

    async def _key(self) -> str:
        """For the API. It works for an hour, then this gets a new one."""
        async with self._login_lock:
            account = await self.cubby.state.get("railway", {})
            if account.get("key"):
                return account["key"]
            if not account.get("refresh"):
                raise BadKey
            if time.time() < account["until"]:
                return account["access"]
            tokens = await _get_tokens(grant_type="refresh_token", refresh_token=account["refresh"], client_id=account["client"])
            await self._save(**{"refresh": account["refresh"], **tokens})
            return tokens["access"]

    # ---- everything on your account

    async def look(self) -> dict:
        """{used, places, is_full, status: {service: "awake", "asleep", "starting" or "stopped"}, problem}. Without an answer
        of Railway it is the last one. Empty when Railway does not know us any more."""
        async with self._look_lock:
            if time.time() < self._look_again_at:
                return self._seen
            self._look_again_at = time.time() + LOOK_SECONDS  # also after a problem: maybe we asked too much
            key = ""
            try:
                key = await self._key()
                self._seen = {**await self._look(key), "problem": ""}
            except BadKey:
                if not key or not await self._knows_us(key):
                    await self.log_out()
                    return self._seen  # nothing
                self._seen = {**self._seen, "problem": "Railway did not say how it is now."}
            except (ApiError, httpx.HTTPError) as error:
                print(f"[mc] Railway did not say how it is: {error!r}", flush=True)
                self._seen = {**self._seen, "problem": "Railway is not answering."}
            if "starting" in self._seen.get("status", {}).values():
                self._look_again_at = time.time() + 20
            return self._seen

    def look_again(self) -> None:
        """Something changed on Railway."""
        self._look_again_at = 0

    async def _look(self, key: str) -> dict:
        account = await self.cubby.state.get("railway", {})
        if not account.get("project"):
            return {"used": 0, "places": PLACES["FREE"], "is_full": False, "status": {}}
        try:
            edges = (await _ask(key, FIND_ALL, id=account["environment"]))["environment"]["serviceInstances"]["edges"]
        except NotFound:  # you deleted the project on Railway
            edges = []
        services = [edge["node"] for edge in edges if not edge["node"].get("deletedAt")]
        plan = await self._find_plan(key, account["project"])
        places = PLACES.get(plan, PLACES["FREE"])
        return {
            "used": len(services), "places": max(places, len(services)),
            "is_full": plan in PLACES and len(services) >= places,  # when we don't know the plan, Railway itself says no
            "status": {service["serviceId"]: SHOWN_AS.get((service.get("latestDeployment") or {}).get("status"), "stopped")
                       for service in services}}

    async def _find_plan(self, key: str, project: str) -> str:
        """FREE, TRIAL, HOBBY or PRO. "" when Railway does not tell it."""
        if time.time() > self._plan_until:
            self._plan_until = time.time() + PLAN_SECONDS
            try:
                plan = (await _ask(key, FIND_PLAN, id=project))["project"]["workspace"]["plan"]
                if plan == "HOBBY" and await self._is_trial(key, project):
                    plan = "TRIAL"
                self._plan = plan
            except (BadKey, ApiError, httpx.HTTPError, KeyError, TypeError) as error:
                print(f"[mc] Railway did not tell the plan: {error!r}", flush=True)
        return self._plan

    async def _is_trial(self, key: str, project: str) -> bool:
        """Railway calls the first 30 days HOBBY too, but with less room."""
        try:
            return bool((await _ask(key, FIND_TRIAL, id=project))["project"]["workspace"]["customer"]["isTrialing"])
        except (BadKey, ApiError, httpx.HTTPError, KeyError, TypeError) as error:
            print(f"[mc] Railway did not tell if this is a trial: {error!r}", flush=True)
            return False

    async def _save(self, **changes) -> dict:
        account = {**await self.cubby.state.get("railway", {}), **changes}
        await self.cubby.state.put("railway", account)
        return account

    # ---- the listener of a server

    async def put_listener(self, server_id: str, config: dict, gate_url: str) -> dict:
        """Makes the listener of this server, or repairs it. Gives what to save in the config. Hold `lock` from before you
        read the config until it is saved, or a second try makes a second service."""
        key = ""
        try:
            key = await self._key()
            account = await self._project(key)
            service = await self._service(key, account, server_id, config.get("gate_service"))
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
            if key and await self._knows_us(key):  # Railway also says "not authorized" when only this is not allowed
                raise ApiError(f"Railway does not allow this ({error}). Look on railway.com if your account is OK.", 502) from error
            await self.log_out()
            raise ApiError("Railway does not know you any more. Connect it again.") from error
        except httpx.HTTPError as error:
            raise ApiError(f"Railway is not answering ({type(error).__name__}). Try again.", 502) from error
        finally:
            self.look_again()
        return {"gate_service": service, "gate_address": address}

    async def _knows_us(self, key: str) -> bool:
        try:
            await _ask(key, FIND_WORKSPACES)
        except BadKey:
            return False
        except (ApiError, httpx.HTTPError):
            pass  # no answer is no reason to log you out
        return True

    async def remove_listener(self, config: dict) -> None:
        """Only the service that Cubby made."""
        if not config.get("gate_service"):
            return
        try:
            await self._delete(await self._key(), config["gate_service"])
        except (ApiError, BadKey, httpx.HTTPError) as error:
            print(f"[mc] the Railway service is not deleted: {error!r}", flush=True)
        self.look_again()

    # ---- the steps

    async def _project(self, key: str) -> dict:
        account = await self.cubby.state.get("railway", {})
        if account.get("project"):
            try:
                found = (await _ask(key, FIND_PROJECT, id=account["project"]))["project"]
            except (BadKey, NotFound):
                found = None
            if found and not found["deletedAt"]:
                return account  # else you deleted it on Railway
        made = (await _ask(key, MAKE_PROJECT, input={"name": "cubby", "workspaceId": account["workspace"]}))["projectCreate"]
        return await self._save(project=made["id"], environment=made["environments"]["edges"][0]["node"]["id"])

    async def _service(self, key: str, account: dict, server_id: str, old: str | None) -> str:
        if old:
            services = (await _ask(key, FIND_SERVICES, id=account["project"]))["project"]["services"]["edges"]
            if any(service["node"]["id"] == old for service in services):
                return old
        made = await _ask(key, MAKE_SERVICE, input={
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
            await asyncio.sleep(3)
            try:
                status = (await _ask(key, FIND_START, id=start))["deployment"]["status"]
            except (ApiError, httpx.HTTPError) as error:  # one missed answer is not a problem
                print(f"[mc] Railway did not say if it started: {error!r}", flush=True)
                continue
            if status in ("SUCCESS", "SLEEPING"):
                return
            if status in ("FAILED", "CRASHED", "REMOVED", "SKIPPED"):
                raise ApiError("Railway could not start it. Look on railway.com what is wrong, then try again.", 502)
            if status == "NEEDS_APPROVAL":
                raise ApiError("Railway wants you to approve it on railway.com first. Then try again.", 502)
        # Everything is made, and the address works as soon as Railway has started it.
        print("[mc] Railway is slow, the listener starts later", flush=True)

    async def _delete(self, key: str, service: str) -> None:
        try:
            await _ask(key, DELETE_SERVICE, id=service)
        except (ApiError, BadKey, httpx.HTTPError) as error:
            print(f"[mc] the Railway service is not deleted: {error!r}", flush=True)


def _packed_listener() -> str:
    return base64.b64encode(zlib.compress(LISTENER.read_bytes(), 9)).decode()


async def _make_client(back: str) -> str:
    """Railway lets an app make itself known, without an account."""
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            answer = await client.post(RAILWAY + "/oauth/register", json={
                "client_name": "Cubby", "redirect_uris": [back], "application_type": "web", "scope": RIGHTS,
                "grant_types": ["authorization_code", "refresh_token"], "response_types": ["code"],
                "token_endpoint_auth_method": "none"})
            return answer.json()["client_id"]
        except httpx.HTTPError as error:
            raise ApiError(f"Railway is not answering ({type(error).__name__}). Try again.", 502) from error
        except (ValueError, KeyError):
            raise ApiError(f"Railway does not let Cubby log in now ({answer.status_code}). Try again later.", 502) from None


async def _get_tokens(**question) -> dict:
    """{access, until, refresh}"""
    async with httpx.AsyncClient(timeout=30) as client:
        answer = await client.post(RAILWAY + "/oauth/token", data=question)
    if answer.status_code not in (200, 400, 401):  # only 400 and 401 are about the login
        raise ApiError(f"Railway gave no good answer ({answer.status_code}). Try again.", 502)
    try:
        body = answer.json()
        tokens = {"access": body["access_token"], "until": time.time() + int(body.get("expires_in", 3600)) - 120}
    except (ValueError, KeyError):
        raise BadKey(f"{answer.status_code}") from None
    return {**tokens, "refresh": body["refresh_token"]} if body.get("refresh_token") else tokens


async def _ask(key: str, question: str, **variables) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        answer = await client.post(API, json={"query": question, "variables": variables}, headers={"Authorization": f"Bearer {key}"})
    if answer.status_code == 429:
        raise ApiError("Railway got too many questions. Try again in an hour.", 502)
    try:
        body = answer.json()
    except ValueError:
        raise ApiError(f"Railway gave no good answer ({answer.status_code}). Try again.", 502) from None
    if body.get("errors"):
        problem = str(body["errors"][0].get("message") or "unknown problem")
        if answer.status_code == 401 or re.search(r"not authorized|unauthorized|invalid token", problem, re.I):
            raise BadKey(problem)
        raise (NotFound if re.search(r"not found", problem, re.I) else ApiError)(f"Railway says: {problem[:200]}", 502)
    return body["data"]
