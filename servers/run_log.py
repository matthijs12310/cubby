"""Saves the log of every run on the Volume, for the Logs tab. Runs inside the supervisor (mc_supervisor.py).

A file is called after the time of the start: logs/<server>/1766400000.log, or 1766400000-error.log when it went wrong.
It is not in the folder of the server, because plugins can change what is there.
"""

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
        self.is_on = False

    def start(self) -> None:
        self.is_on = True
        threading.Thread(target=self._save_often, daemon=True).start()

    def _save_often(self) -> None:
        self._forget_old()
        while True:
            time.sleep(SAVE_EVERY_S)
            self.save()

    def _forget_old(self) -> None:
        try:
            for old in sorted(self.path.parent.glob("*.log"))[: 1 - KEEP]:
                old.unlink()
        except OSError:
            pass

    def add(self, line: str) -> None:
        self.lines.append(line)

    def save(self) -> None:
        """A log that can't be saved must never stop the game."""
        with self.lock:
            text = "".join(f"{self.lines.popleft()}\n" for _ in range(len(self.lines)))
            if not text or not self.is_on:
                return
            try:
                self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with self.path.open("ab") as file:
                    file.write(text.encode("utf-8", "replace"))
                if self.path.stat().st_size > MOST:
                    newest = self.path.read_bytes()[-MOST // 2:]
                    self.path.write_bytes(newest[newest.find(b"\n") + 1:])
            except OSError as error:
                print("The log can't be saved:", error, flush=True)

    def finish(self, went_wrong: bool) -> None:
        self.save()
        if went_wrong and self.path.exists():
            with self.lock:
                self.path = self.path.rename(self.path.with_name(f"{self.path.stem}-error.log"))
