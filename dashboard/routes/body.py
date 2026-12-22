"""Reading what the page sent."""

from fastapi import Request


async def read_json(request: Request) -> dict:
    """The JSON object in the request. Empty when there is none."""
    try:
        body = await request.json()
    except Exception:
        return {}
    return body if isinstance(body, dict) else {}


class TooLarge(Exception):
    pass


async def save_upload(request: Request, file, max_bytes: int) -> int:
    """Writes the upload to `file` part by part, so a big file does not need much memory. Gives its size."""
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > max_bytes:
            raise TooLarge
        file.write(chunk)
    file.flush()
    return size
