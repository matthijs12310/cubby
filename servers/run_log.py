"""Saves the log of every run on the Volume, for the Logs tab. Runs inside the supervisor (mc_supervisor.py).

A file is called after the time of the start: logs/<server>/1766400000.log, or 1766400000-error.log when it went wrong.
It is not in the folder of the server, because plugins can change what is there.

While the game runs, the supervisor has only the rights of the game (own_user.py), and those can't open this folder. So
the file is opened before that, and stays open.
"""

import os
import threading
import time
from collections import deque
from pathlib import Path

KEEP = 30  # logs of each server
MOST = 5 << 20  # bytes of one log. After that the oldest half goes away
SAVE_EVERY_S = 5


class RunLog:
    def __init__(self, folder: Path):
        self.path = folder / f"{time.time():.0f}.log"
        self.lines: deque[str] = deque()  # not saved yet
        self.lock = threading.Lock()
        self.file: int | None = None

    def start(self) -> None:
        """Call this as root. A log that can't be saved must never stop the game."""
        try:
            self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            for old in sorted(self.path.parent.glob("*.log"))[: 1 - KEEP]:
                old.unlink()
            self.file = os.open(self.path, os.O_RDWR | os.O_CREAT | os.O_APPEND, 0o600)
        except OSError as error:
            print("The log can't be saved:", error, flush=True)
            return
        threading.Thread(target=self._save_often, daemon=True).start()

    def _save_often(self) -> None:
        while True:
            time.sleep(SAVE_EVERY_S)
            self.save()

    def add(self, line: str) -> None:
        self.lines.append(line)

    def save(self) -> None:
        with self.lock:
            text = "".join(f"{self.lines.popleft()}\n" for _ in range(len(self.lines)))
            if not text or self.file is None:
                return
            try:
                self._write(text.encode("utf-8", "replace"))
                size = os.fstat(self.file).st_size
                if size > MOST:
                    newest = os.pread(self.file, MOST // 2, size - MOST // 2)
                    os.ftruncate(self.file, 0)
                    self._write(newest[newest.find(b"\n") + 1:])
            except OSError as error:
                print("The log can't be saved:", error, flush=True)

    def _write(self, data: bytes) -> None:
        while data:
            data = data[os.write(self.file, data):]

    def finish(self, went_wrong: bool) -> None:
        """After the game, as root again."""
        self.save()
        if not went_wrong or self.file is None:
            return
        try:
            self.path = self.path.rename(self.path.with_name(f"{self.path.stem}-error.log"))
        except OSError as error:
            print("The log can't get its other name:", error, flush=True)
