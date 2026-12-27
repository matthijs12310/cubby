"""Import a world: the page sends the zip in parts, and a function on Modal makes a normal backup of it."""

import io
import re

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from ..calls import result_of
from ..cubby import Cubby
from ..errors import ApiError, NoAnswer
from .body import read_json

PART_BYTES = 8 * 1024 * 1024  # the page uses the same number
MAX_PARTS = 1280  # 10 GB
UPLOAD_ID = re.compile(r"[0-9a-f]{16}")


def make_router(cubby: Cubby) -> APIRouter:
    router = APIRouter()

    @router.put("/api/mc/servers/{server_id}/import/{upload_id}/{part}")
    async def save_part(server_id: str, upload_id: str, part: int, request: Request):
        if not UPLOAD_ID.fullmatch(upload_id) or not 0 <= part < MAX_PARTS:
            raise ApiError("Bad upload")
        await cubby.server(server_id)
        data = bytearray()
        async for chunk in request.stream():
            data += chunk
            if len(data) > PART_BYTES:
                raise ApiError("Upload part is too large", 413)
        async with cubby.volume.batch_upload.aio(force=True) as upload:
            upload.put_file(io.BytesIO(bytes(data)), f"/servers/{server_id}/import-{upload_id}/part-{part:05d}")
        return {"ok": True}

    @router.post("/api/mc/servers/{server_id}/import/{upload_id}")
    async def finish(server_id: str, upload_id: str, request: Request):
        """All parts are there: make a backup of it."""
        if not UPLOAD_ID.fullmatch(upload_id) or server_id not in await cubby.servers():
            raise ApiError("Bad upload")
        parts = (await read_json(request)).get("parts")
        if not isinstance(parts, int) or not 1 <= parts <= MAX_PARTS:
            raise ApiError("Bad upload")
        call = await cubby.modal.world_tool.spawn.aio(server_id, f"{upload_id}:{parts}", "import")
        return {"ok": True, "call": call.object_id}

    @router.get("/api/mc/servers/{server_id}/import/{call_id}")
    async def progress(server_id: str, call_id: str):
        if not re.fullmatch(r"fc-[A-Za-z0-9]{10,40}", call_id):
            raise ApiError("Bad upload")
        try:
            result = await result_of(call_id)
        except (TimeoutError, NoAnswer):  # NoAnswer: Modal does not answer now. The import goes on.
            return {"ok": True, "busy": True}
        except Exception as error:
            raise ApiError(f"Import failed: {str(error)[:120]}", 502) from error
        return JSONResponse(result, status_code=200 if result.get("ok") else 400)

    return router
