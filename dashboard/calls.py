"""Asks Modal about our functions and machines.

Sometimes Modal does not answer for a moment. That says nothing about the machine, so it never counts as "it is off":
then a second machine could open the same world. These ask again, and then give NoAnswer."""

import asyncio

import modal
from modal.exception import ConnectionError, InternalError, ResourceExhaustedError, ServiceError

from .errors import NoAnswer

NO_ANSWER = (ConnectionError, InternalError, ResourceExhaustedError, ServiceError)
TRIES = 3


async def ask_modal(work):
    """The answer of `await work()`."""
    for attempt in range(1, TRIES + 1):
        try:
            return await work()
        except NO_ANSWER as error:
            if attempt == TRIES:
                raise NoAnswer() from error
            await asyncio.sleep(0.4 * attempt)


async def result_of(call_id: str):
    """What the function gave back. TimeoutError: it is still busy. Another error than NoAnswer: the function failed."""
    return await ask_modal(lambda: modal.FunctionCall.from_id(call_id).get.aio(timeout=0))


async def is_busy(call_id: str) -> bool:
    try:
        await result_of(call_id)
    except TimeoutError:
        return True
    except NoAnswer:
        raise
    except Exception:
        pass
    return False


async def is_on(sandbox_id: str) -> bool:
    async def look():
        sandbox = await modal.Sandbox.from_id.aio(sandbox_id)
        return (await sandbox.poll.aio()) is None

    try:
        return await ask_modal(look)
    except NoAnswer:
        raise
    except Exception:
        return False


async def end(call_id: str | None = None, sandbox_id: str | None = None) -> None:
    """Ends the machine at once."""
    async def work():
        if call_id:
            await modal.FunctionCall.from_id(call_id).cancel.aio(terminate_containers=True)
        if sandbox_id:
            sandbox = await modal.Sandbox.from_id.aio(sandbox_id)
            await sandbox.terminate.aio()

    try:
        await ask_modal(work)
    except NoAnswer:
        raise
    except Exception as error:
        print(f"[modal] end: {error!r}", flush=True)  # it is gone already
