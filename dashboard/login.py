"""The passphrase, the login cookie, and a limit on wrong tries.

setup.py saves a hash of the passphrase in a Modal Secret, never the passphrase itself. The cookie holds only the time
when it ends, signed with a secret key, so nobody can make one."""

import base64
import hashlib
import hmac
import json
import os
import threading
import time

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from starlette.requests import HTTPConnection

from .errors import ApiError
from .routes.body import read_json

COOKIE = "mcg_session"
COOKIE_SECONDS = 7 * 24 * 3600
MAX_WRONG_TRIES = 6
WRONG_TRIES_SECONDS = 300


def _to_text(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _from_text(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


class Login:
    def __init__(self):
        self._salt = os.environ.get("DASH_PASS_SALT", "").strip()
        self._hash = os.environ.get("DASH_PASS_HASH", "").strip()
        self._cookie_key = os.environ.get("SESSION_SECRET", "").strip().encode("utf-8")
        self._wrong_tries = WrongTries()

    def is_logged_in(self, connection: HTTPConnection) -> bool:
        if not self._cookie_key:
            return False
        content, dot, signature = connection.cookies.get(COOKIE, "").partition(".")
        if not dot or not hmac.compare_digest(signature.encode(), self._sign(content).encode()):
            return False
        try:
            return int(json.loads(_from_text(content)).get("exp", 0)) > int(time.time())
        except Exception:
            return False

    async def must_be_logged_in(self, connection: HTTPConnection) -> None:
        """For `dependencies=[Depends(...)]`: every address of that router needs the login."""
        if not self.is_logged_in(connection):
            raise ApiError("unauthorized", 401)

    def _sign(self, content: str) -> str:
        return _to_text(hmac.new(self._cookie_key, content.encode("utf-8"), hashlib.sha256).digest())

    def _new_cookie(self) -> str:
        content = _to_text(json.dumps({"exp": int(time.time()) + COOKIE_SECONDS}).encode("utf-8"))
        return f"{content}.{self._sign(content)}"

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

    def make_router(self) -> APIRouter:
        router = APIRouter()

        @router.post("/api/login")
        async def log_in(request: Request):
            visitor = _address_of(request)
            if self._wrong_tries.too_many(visitor):
                raise ApiError("Too many attempts", 429)
            if not self._is_right(str((await read_json(request)).get("password") or "")):
                self._wrong_tries.add(visitor)
                raise ApiError("Invalid passphrase", 401)
            self._wrong_tries.clear(visitor)
            response = JSONResponse({"ok": True})
            response.set_cookie(COOKIE, self._new_cookie(), max_age=COOKIE_SECONDS, path="/",
                                httponly=True, secure=True, samesite="lax")
            return response

        @router.post("/api/logout")
        async def log_out():
            response = JSONResponse({"ok": True})
            response.delete_cookie(COOKIE, path="/")
            return response

        return router


class WrongTries:
    """How often each visitor typed a wrong passphrase in the last minutes."""

    def __init__(self):
        self._times: dict[str, list[float]] = {}
        self._lock = threading.Lock()

    def _recent(self, visitor: str) -> list[float]:
        now = time.monotonic()
        return [when for when in self._times.get(visitor, []) if now - when < WRONG_TRIES_SECONDS]

    def too_many(self, visitor: str) -> bool:
        with self._lock:
            return len(self._recent(visitor)) >= MAX_WRONG_TRIES

    def add(self, visitor: str) -> None:
        with self._lock:
            self._times[visitor] = [*self._recent(visitor), time.monotonic()]

    def clear(self, visitor: str) -> None:
        with self._lock:
            self._times.pop(visitor, None)


def _address_of(request: Request) -> str:
    """Modal puts the address of the visitor in this header."""
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"
