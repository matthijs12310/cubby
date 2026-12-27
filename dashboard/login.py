"""The passphrase, the login cookie, logging out, and a limit on wrong tries. Passkeys are in passkeys.py.

setup.py saves a hash of the passphrase in a Modal Secret, never the passphrase itself. The cookie holds only the time
when it ends, signed with a secret key, so nobody can make one. Logins that ended too early are in the Dict."""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.requests import HTTPConnection

from .errors import ApiError
from .routes.body import read_json
from .state_cache import CachedDict

COOKIE = "mcg_session"
COOKIE_SECONDS = 7 * 24 * 3600
KNOWN_COOKIE = "mcg_known"  # this browser logged in before
KNOWN_SECONDS = 365 * 24 * 3600

MAX_TRIES = 6  # of one visitor
TRIES_SECONDS = 5 * 60
MAX_STRANGER_TRIES = 50  # of all strangers together, because one person can have many addresses
STRANGER_SECONDS = 3600


def to_text(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def from_text(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _mark_of(signed: str) -> str:
    return hashlib.sha256(signed.encode()).hexdigest()[:32]


class Login:
    def __init__(self, state: CachedDict):
        self._salt = os.environ.get("DASH_PASS_SALT", "").strip()
        self._hash = os.environ.get("DASH_PASS_HASH", "").strip()
        self._key = os.environ.get("SESSION_SECRET", "").strip().encode("utf-8")
        self._state = state
        self._lock = asyncio.Lock()
        self._tries = Tries(state)
        self.needs_passkey = None  # passkeys.py puts a function here: is the passphrase off?

    # ---- signed texts

    def _sign(self, content: str) -> str:
        return to_text(hmac.new(self._key, content.encode("utf-8"), hashlib.sha256).digest())

    def make_signed(self, seconds: float, purpose: str = "") -> str:
        """`purpose`: so that a text for one thing is not good for another. A login has none."""
        content = to_text(json.dumps({"exp": time.time() + seconds, "id": secrets.token_urlsafe(9)}).encode("utf-8"))
        return f"{content}.{self._sign(purpose + content)}"

    def ends_at(self, signed: str, purpose: str = "") -> float:
        """0 when we did not make this, or when it ended."""
        content, dot, signature = signed.partition(".")
        if not self._key or not dot or not hmac.compare_digest(signature.encode(), self._sign(purpose + content).encode()):
            return 0
        try:
            ends_at = float(json.loads(from_text(content))["exp"])
        except Exception:
            return 0
        return ends_at if ends_at > time.time() else 0

    def key_mark(self) -> str:
        """Another one after you choose a new passphrase, because the setup then makes a new key too."""
        return self._sign("mark.")[:16]

    # ---- logins

    async def is_logged_in(self, connection: HTTPConnection) -> bool:
        cookie = connection.cookies.get(COOKIE, "")
        ends_at = self.ends_at(cookie)
        if not ends_at:
            return False
        try:
            ended = await self._state.get_recent("login_ended", {})
        except Exception as error:
            raise ApiError("Modal is not answering. Try again.", 502) from error
        return _mark_of(cookie) not in ended.get("one", {}) and ends_at - COOKIE_SECONDS >= ended.get("before", 0)

    async def must_be_logged_in(self, connection: HTTPConnection) -> None:
        """For `dependencies=[Depends(...)]`: every address of that router needs the login."""
        if not await self.is_logged_in(connection):
            raise ApiError("unauthorized", 401)

    async def end(self, signed: str, purpose: str = "") -> bool:
        """This signed text is not good any more. False when it was so already."""
        ends_at = self.ends_at(signed, purpose)
        if not ends_at:
            return False
        async with self._lock:
            ended = await self._state.get("login_ended", {})
            one = {mark: end for mark, end in ended.get("one", {}).items() if end > time.time()}
            if _mark_of(signed) in one:
                return False
            await self._state.put("login_ended", {**ended, "one": {**one, _mark_of(signed): ends_at}})
        return True

    async def _end_all(self) -> None:
        async with self._lock:
            await self._state.put("login_ended", {"before": time.time()})

    def open_door(self) -> JSONResponse:
        """The answer that logs this browser in."""
        response = JSONResponse({"ok": True})
        for name, value, seconds in ((COOKIE, self.make_signed(COOKIE_SECONDS), COOKIE_SECONDS),
                                     (KNOWN_COOKIE, self.make_signed(KNOWN_SECONDS, "known."), KNOWN_SECONDS)):
            response.set_cookie(name, value, max_age=seconds, path="/", httponly=True, secure=True, samesite="lax")
        return response

    # ---- the passphrase

    def _is_right(self, passphrase: str) -> bool:
        if not (self._salt and self._hash and passphrase):
            return False
        try:
            expected = bytes.fromhex(self._hash)
            found = hashlib.scrypt(passphrase.encode("utf-8"), salt=bytes.fromhex(self._salt),
                                   n=16384, r=8, p=1, dklen=len(expected))
            return hmac.compare_digest(found, expected)
        except Exception:
            return False

    async def check_passphrase(self, request: Request, passphrase: str) -> bool:
        """Every try counts before we look at it, so many at the same moment do not help."""
        known = request.cookies.get(KNOWN_COOKIE, "")
        is_known = bool(self.ends_at(known, "known."))
        visitor = self._sign(f"visitor.{known if is_known else _address_of(request)}")[:16]
        await self._tries.add(visitor, is_known)
        is_right = await asyncio.to_thread(self._is_right, passphrase)
        if is_right:
            await self._tries.forget(visitor)
        return is_right

    def make_router(self) -> APIRouter:
        router = APIRouter()

        @router.post("/api/login")
        async def log_in(request: Request):
            if await self.needs_passkey():
                raise ApiError("Use your passkey", 403)
            if not await self.check_passphrase(request, str((await read_json(request)).get("password") or "")):
                raise ApiError("Wrong passphrase", 401)
            return self.open_door()

        @router.post("/api/logout")
        async def log_out(request: Request):
            """Also for someone who copied this login."""
            await self.end(request.cookies.get(COOKIE, ""))
            response = JSONResponse({"ok": True})
            response.delete_cookie(COOKIE, path="/")
            return response

        @router.post("/api/logout/others")
        async def log_out_others(request: Request):
            """Everywhere, but this browser gets a new login."""
            await self.must_be_logged_in(request)
            await self._end_all()
            return self.open_door()

        return router


class Tries:
    """How often the passphrase was tried. In the Dict, so it goes on when Cubby starts again."""

    def __init__(self, state: CachedDict):
        self._state = state
        self._lock = asyncio.Lock()
        self._closed: dict[str, float] = {}  # until when we refuse at once. Then a flood of tries costs nothing.

    async def add(self, visitor: str, is_known: bool) -> None:
        """Stops with an error when there were too many. A browser that logged in before has its own count, so strangers
        can't keep you out of your own Cubby."""
        who = visitor if is_known else ""
        self._refuse(visitor, who)
        async with self._lock:
            self._refuse(visitor, who)
            now = time.time()
            tries = await self._read(now)
            own = [when for when, one, _ in tries if one == visitor and now - when < TRIES_SECONDS]
            strangers = [when for when, _, known in tries if not known]
            if len(own) >= MAX_TRIES:
                self._closed[visitor] = min(own) + TRIES_SECONDS
            elif not is_known and len(strangers) >= MAX_STRANGER_TRIES:
                self._closed[""] = min(strangers) + STRANGER_SECONDS
            self._refuse(visitor, who)
            await self._save([*tries, [now, visitor, is_known]])

    async def forget(self, visitor: str) -> None:
        """The right one."""
        async with self._lock:
            await self._save([one for one in await self._read(time.time()) if one[1] != visitor])

    def _refuse(self, visitor: str, who: str) -> None:
        now = time.time()
        self._closed = {name: until for name, until in self._closed.items() if until > now}
        if until := max(self._closed.get(visitor, 0), self._closed.get(who, 0)):
            minutes = int((until - now) // 60) + 1
            raise ApiError(f"Too many tries. Wait {minutes} minute{'s' if minutes > 1 else ''}.", 429)

    async def _read(self, now: float) -> list:
        try:
            return [one for one in await self._state.get("login_tries", []) if now - one[0] < STRANGER_SECONDS]
        except Exception as error:
            raise ApiError("Modal is not answering. Try again.", 502) from error

    async def _save(self, tries: list) -> None:
        try:
            await self._state.put("login_tries", tries)
        except Exception as error:
            raise ApiError("Modal is not answering. Try again.", 502) from error


def _address_of(request: Request) -> str:
    """Modal puts the address of the visitor here. What a visitor writes in the header themself, Modal takes away."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
