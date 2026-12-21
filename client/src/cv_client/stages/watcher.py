"""One folder, watched; and the watchers, run side by side.

A :class:`FolderWatcher` reads one state folder over and over, and hands each
entry in it, in name order, to its :class:`Strategy`, which decides where it
goes next. Names starting with ``.`` are skipped: that is how anything still
being written stays invisible.

:class:`Watchers` runs each folder watcher on a thread of its own, and the
part that talks to you — the approval loop — here, on the main thread, so
Ctrl-C lands where it can stop everything.

``q`` stops gently: each watcher finishes the entry it has started, and all
of them are waited for. Ctrl-C is not handled here at all. It propagates, the
threads (daemons) go with the process, and whatever was interrupted is still
in its folder at the next start.
"""

from __future__ import annotations

import threading
import traceback
from pathlib import Path
from typing import Callable, Dict, List, Optional, Protocol

from .terminal import Console

POLL_SECONDS = 2.0


class Strategy(Protocol):
    """What happens to one entry of a watched folder."""

    #: Entries that failed on a server call: the exit code.
    failures: int

    def handle(self, entry: Path) -> None: ...


def entries(folder: Path) -> List[Path]:
    """What a watcher sees in ``folder``: every entry not starting with ``.``, by name."""
    return sorted(p for p in folder.iterdir() if not p.name.startswith(".")) if folder.is_dir() else []


class FolderWatcher:
    """Hands each entry of one folder to its strategy, one at a time, until stopped."""

    def __init__(self, folder: Path, strategy: Strategy, *, poll_seconds: float = POLL_SECONDS) -> None:
        self.folder = Path(folder)
        self.strategy = strategy
        self.poll_seconds = poll_seconds
        #: The entry being handled right now, for "finishing ..." on q.
        self.current: Optional[str] = None

    def run(self, stop: threading.Event) -> None:
        """Until stopped. An entry already started is always finished first."""
        while not stop.is_set():
            self.scan(stop)
            stop.wait(self.poll_seconds)

    def scan(self, stop: Optional[threading.Event] = None) -> None:
        """Every entry once, in name order."""
        for entry in entries(self.folder):
            if stop is not None and stop.is_set():
                return
            if not entry.exists():  # moved by hand meanwhile
                continue
            self.current = entry.name
            try:
                self.strategy.handle(entry)
            finally:
                self.current = None


class Watchers:
    """Starts the folder watchers, runs the approval loop, and stops them all when it returns."""

    def __init__(
        self,
        watchers: Dict[str, FolderWatcher],
        foreground: Callable[[threading.Event], None],
        console: Console,
        *,
        join_seconds: float = 0.5,
    ) -> None:
        #: Thread name -> watcher.
        self.watchers = watchers
        #: The main thread's loop; it returns when you quit, or when there is nothing left.
        self.foreground = foreground
        self.console = console
        self.join_seconds = join_seconds
        self._crashed = False

    def run(self) -> int:
        """Until the approval loop returns. 1 if a posting failed or a watcher crashed, else 0."""
        stop = threading.Event()
        threads = [self._start(name, watcher, stop) for name, watcher in self.watchers.items()]
        self.foreground(stop)
        stop.set()
        self._wait(threads)
        self.console.say("⏹ stopped.")
        failures = sum(watcher.strategy.failures for watcher in self.watchers.values())
        return 1 if failures or self._crashed else 0

    def _start(self, name: str, watcher: FolderWatcher, stop: threading.Event) -> threading.Thread:
        """A watcher on a daemon thread. A crash stops everything, loudly."""

        def guarded() -> None:
            try:
                watcher.run(stop)
            except Exception:
                self._crashed = True
                self.console.say(f"✗ the {name} watcher stopped:\n{traceback.format_exc().rstrip()}")
                stop.set()

        thread = threading.Thread(target=guarded, name=name, daemon=True)
        thread.start()
        return thread

    def _wait(self, threads: List[threading.Thread]) -> None:
        """Join in short steps: a lock wait cannot be interrupted on Windows,
        and Ctrl-C has to stay a way out while the last CV is finished."""
        busy = [f"{name}/{w.current}" for name, w in self.watchers.items() if w.current]
        if busy:
            self.console.say(f"⏳ finishing {' and '.join(busy)}. Ctrl-C to stop now.")
        while any(thread.is_alive() for thread in threads):
            for thread in threads:
                thread.join(timeout=self.join_seconds)


__all__ = ["Strategy", "FolderWatcher", "Watchers", "entries", "POLL_SECONDS"]
