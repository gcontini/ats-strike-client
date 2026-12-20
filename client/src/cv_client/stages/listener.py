"""``clipboard``'s extra stage: each posting you copy, dropped into the inbox.

The clipboard is one more way to put a ``.txt`` into ``--in``; from there on
everything is ``watch``'s. The free check comes first, so copying a password
or a line of code never writes anything, anywhere.
"""

from __future__ import annotations

import threading
from datetime import datetime
from pathlib import Path
from typing import Optional, Protocol

from cv_contracts import static_jd_guess

from ..workspace import free
from .terminal import Console, TaggedLog

#: How often the source is read.
POLL_SECONDS = 2.0
#: What a copied posting is called in the inbox: in the order it was copied,
#: and never the name of an earlier one filed under ``error/`` the same day.
NAME_FORMAT = "clipboard-%y-%m-%d-%H-%M-%S.txt"


class JDSource(Protocol):
    """Where postings come from."""

    def poll(self) -> Optional[str]:
        """The next new text, or ``None`` if nothing new has arrived."""
        ...


class Feed:
    """Writes each new posting from a source into the inbox, until stopped."""

    def __init__(self, source: JDSource, inbox: Path, console: Console, *, poll_seconds: float = POLL_SECONDS) -> None:
        self.source = source
        self.inbox = Path(inbox)
        self.console = console
        self.poll_seconds = poll_seconds

    def run(self, stop: threading.Event) -> None:
        while not stop.is_set():
            text = self.source.poll()
            if text is not None:
                self.take(text)
            stop.wait(self.poll_seconds)

    def busy(self) -> Optional[str]:
        return None  # a write is never left half-done

    def take(self, text: str) -> Optional[Path]:
        """One copied text: the file it became in the inbox, or ``None``."""
        log = TaggedLog(self.console, "clipboard")
        if not static_jd_guess(text):
            log.step(f"✗ not a job description ({len(text)} chars, nothing kept)")
            return None
        target = free(self.inbox / datetime.now().strftime(NAME_FORMAT))
        # Hidden while it is written: the inbox skips names starting with ".".
        staged = target.with_name(f".{target.name}")
        staged.write_text(text, encoding="utf-8")
        staged.rename(target)
        log.step(f"📋 copied into {target.name}")
        return target


__all__ = ["JDSource", "Feed", "POLL_SECONDS"]
