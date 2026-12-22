"""Cubby keeps its settings in a Modal Dict. Reading it takes about 100 ms, and the page asks every few seconds.
So this keeps a copy of what was read in memory."""

import asyncio
import copy
import time

MAX_COPIES = 300
FRESH_SECONDS = 1  # a copy this new is not read again
TOO_OLD_SECONDS = 60  # a copy this old is not shown any more


class CachedDict:
    """`get` always asks the Dict: use it for everything that decides or changes something.
    `get_recent` gives the copy at once and reads again in the background: use it only to show something."""

    def __init__(self, modal_dict):
        self._dict = modal_dict
        self._copies: dict = {}  # key -> (when, value)
        self._changes: dict = {}  # key -> how often it changed here, so an old answer never replaces a new one
        self._reading: dict = {}  # key -> the task that reads it in the background

    async def get(self, key, default=None):
        changes_before = self._changes.get(key, 0)
        value = await self._dict.get.aio(key, None)
        if self._changes.get(key, 0) == changes_before:
            self._remember(key, copy.deepcopy(value))
        return default if value is None else value

    async def put(self, key, value, **options):
        self._forget(key)
        done = await self._dict.put.aio(key, value, **options)
        if done is not False:  # False: there was a value already (skip_if_exists)
            self._remember(key, copy.deepcopy(value))
        return done

    async def pop(self, key):
        self._forget(key)
        value = await self._dict.pop.aio(key, None)
        self._remember(key, None)
        return value

    async def get_recent(self, key, default=None):
        when, value = self._copies.get(key, (float("-inf"), None))
        age = time.monotonic() - when
        if age > TOO_OLD_SECONDS:
            return await self.get(key, default)
        if age > FRESH_SECONDS and key not in self._reading:
            self._read_in_background(key)
        return default if value is None else copy.deepcopy(value)

    def _read_in_background(self, key) -> None:
        def finished(task):
            self._reading.pop(key, None)
            if not task.cancelled():
                task.exception()  # looked at, so Python does not complain. The next read tries again.

        task = self._reading[key] = asyncio.create_task(self.get(key))
        task.add_done_callback(finished)

    def _forget(self, key) -> None:
        self._changes[key] = self._changes.get(key, 0) + 1
        self._copies.pop(key, None)

    def _remember(self, key, value) -> None:
        self._changes[key] = self._changes.get(key, 0) + 1
        if isinstance(value, bytes):
            return  # pictures have a memory of their own, see pictures.py
        self._copies[key] = (time.monotonic(), value)
        if len(self._copies) > MAX_COPIES:
            oldest = next(iter(self._copies))
            self._copies.pop(oldest)
