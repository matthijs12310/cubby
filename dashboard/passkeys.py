"""Passkeys: log in with your face, finger or PIN. Only when you want, but with a passkey the passphrase is off.

Your device keeps the secret half, and we save the public half in the Dict. A passkey belongs to one web address, so after
a move you make a new one. All passkeys lost? Log in to Modal on the setup page and choose a new passphrase: the setup then
makes a new key too, and passkeys of an older key do not count (`_is_ours`)."""

import asyncio
import secrets
import time

from fastapi import APIRouter, Depends, Request

from .errors import ApiError
from .login import Login, from_text, to_text
from .routes.body import read_json
from .state_cache import CachedDict

SECONDS = 5 * 60  # to answer your device
MOST = 20
DEVICES = ("iPhone", "iPad", "Android", "Windows", "Mac", "CrOS", "Linux")  # as browsers call them
ELSEWHERE = {"phone": "Phone", "key": "Security key"}


def _host_of(request: Request) -> str:
    return request.headers["host"]


def _how(host: str) -> dict:
    """What the answer of the device must be made for."""
    is_test = host.startswith("localhost:")
    return {"expected_rp_id": host.split(":")[0], "expected_origin": f"http{'' if is_test else 's'}://{host}",
            "require_user_verification": True}


class Passkeys:
    def __init__(self, login: Login, state: CachedDict):
        self._login = login
        self._state = state
        self._lock = asyncio.Lock()
        login.needs_passkey = self.exist

    def _is_ours(self, passkey: dict) -> bool:
        return passkey["key"] == self._login.key_mark()

    def _is_good(self, passkey: dict, host: str) -> bool:
        return passkey["host"] == host and self._is_ours(passkey)

    async def _read(self) -> list[dict]:
        try:
            return await self._state.get("passkeys", [])
        except Exception as error:
            raise ApiError("Modal is not answering. Try again.", 502) from error

    async def exist(self) -> bool:
        """Then the passphrase is off. Also at another address of this Cubby, or that would be a way around it."""
        return any(self._is_ours(one) for one in await self._read())

    async def _use_challenge(self, sent: dict, purpose: str) -> bytes:
        """Each one works once, so nobody can send an old answer again."""
        challenge = str(sent.get("challenge") or "")
        if not await self._login.end(challenge, purpose):
            raise ApiError("This took too long. Try again.", 400)
        return challenge.encode()

    def _challenge(self, purpose: str) -> dict:
        challenge = self._login.make_signed(SECONDS, purpose)
        return {"ok": True, "challenge": challenge, "bytes": to_text(challenge.encode())}

    async def _check(self, sent: dict, purpose: str, host: str, wrong: int) -> None:
        """Stops with an error when this is not one of your passkeys. `wrong`: the status of that error."""
        challenge = await self._use_challenge(sent, purpose)
        credential = sent.get("credential") if isinstance(sent.get("credential"), dict) else {}
        async with self._lock:
            passkeys = await self._read()
            passkey = next((one for one in passkeys if one["id"] == credential.get("id") and self._is_good(one, host)), None)
            if not passkey:
                raise ApiError("Cubby does not know this passkey", wrong)
            from webauthn import verify_authentication_response  # here, so Cubby starts fast without it
            try:
                checked = verify_authentication_response(
                    credential=credential, expected_challenge=challenge, credential_public_key=from_text(passkey["public"]),
                    credential_current_sign_count=passkey["count"], **_how(host))
            except Exception as error:
                raise ApiError("This passkey did not work", wrong) from error
            if checked.new_sign_count != passkey["count"]:
                passkey["count"] = checked.new_sign_count
                await self._state.put("passkeys", passkeys)

    def make_router(self) -> APIRouter:
        router = APIRouter()
        private = [Depends(self._login.must_be_logged_in)]

        @router.post("/api/login/passkey/start")
        async def start_login():
            return self._challenge("in.")

        @router.post("/api/login/passkey")
        async def log_in(request: Request):
            await self._check(await read_json(request), "in.", _host_of(request), 401)
            return self._login.open_door()

        @router.get("/api/passkeys", dependencies=private)
        async def show(request: Request):
            passkeys = [one for one in await self._read() if self._is_good(one, _host_of(request))]
            return {"ok": True, "passkeys": [{name: one[name] for name in ("id", "name", "made")} for one in passkeys]}

        @router.post("/api/passkeys/sure", dependencies=private)
        async def start_sure():
            """Adding and deleting ask for a passkey again, so someone at your open browser can't do that."""
            return self._challenge("sure.")

        @router.post("/api/passkeys/start", dependencies=private)
        async def start_adding(request: Request):
            """The first one needs the passphrase, the next ones a passkey that you have."""
            sent, host = await read_json(request), _host_of(request)
            if await self.exist():
                await self._check(sent, "sure.", host, 403)
            elif not await self._login.check_passphrase(request, str(sent.get("password") or "")):
                raise ApiError("Wrong passphrase", 403)
            passkeys = [one for one in await self._read() if self._is_good(one, host)]
            if len(passkeys) >= MOST:
                raise ApiError("Delete another passkey first.")
            return {**self._challenge("add."), "user": secrets.token_urlsafe(16),
                    "name": host.split("--")[0].split(":")[0], "have": [one["id"] for one in passkeys]}

        @router.post("/api/passkeys", dependencies=private)
        async def add(request: Request):
            sent = await read_json(request)
            challenge = await self._use_challenge(sent, "add.")
            host = _host_of(request)
            from webauthn import verify_registration_response
            try:
                made = verify_registration_response(credential=sent.get("credential") or {}, expected_challenge=challenge, **_how(host))
            except Exception as error:
                raise ApiError("This passkey did not work") from error
            browser = request.headers.get("user-agent", "")
            device = next((name for name in DEVICES if name in browser), "Passkey").replace("CrOS", "Chromebook")
            if sent.get("elsewhere") in ELSEWHERE:  # made from this browser, but it is on something else
                device = ELSEWHERE[sent["elsewhere"]]
            async with self._lock:
                passkeys = [one for one in await self._read() if self._is_ours(one)]  # the old ones go
                await self._state.put("passkeys", [*passkeys, {
                    "id": to_text(made.credential_id), "public": to_text(made.credential_public_key), "count": made.sign_count,
                    "host": host, "key": self._login.key_mark(), "name": device, "made": time.time()}])
            return {"ok": True}

        @router.delete("/api/passkeys/{passkey_id}", dependencies=private)
        async def delete(passkey_id: str, request: Request):
            """Without the last one the passphrase works again."""
            await self._check(await read_json(request), "sure.", _host_of(request), 403)
            async with self._lock:
                await self._state.put("passkeys", [one for one in await self._read() if one["id"] != passkey_id])
            return {"ok": True}

        return router
